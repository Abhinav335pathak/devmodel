# KEDA Predictive Auto-Scaling Lab: Solution Document

This document provides the complete, step-by-step implementation guide, code snippets, and verification instructions for the **KEDA Predictive Auto-Scaling Lab**.

---

## Architecture & Overview

Standard Kubernetes Horizontal Pod Autoscalers (HPA) rely solely on **reactive scaling**—they observe high CPU utilization *after* traffic has surged, leading to latency and user delays while new pods spin up. 

**KEDA (Kubernetes Event-driven Autoscaling)** allows Kubernetes to scale on custom triggers. In this lab, we implement **predictive scaling**:
1. **`metrics-server`** measures real-time pod CPU usage.
2. A lightweight **`forecaster`** microservice queries `metrics-server`, maintains a sliding window of recent readings, and computes a linear regression prediction 30 seconds into the future.
3. **KEDA** polls the forecaster via a `metrics-api` trigger, translates the predicted millicores into a target replica count, and automatically manages the underlying HPA.

---

## Prerequisites & Directory Setup

Ensure you have your cluster running, `metrics-server` installed, and the basic `php-apache` app deployment files (`deployment.yaml` and `service.yaml`) ready from the preceding HPA lab.

Create a working directory and clean up any pre-existing autoscalers:

```bash
mkdir -p k8s-keda
cd k8s-keda

# Remove any existing HPA to prevent conflict with KEDA
kubectl delete hpa php-apache --ignore-not-found
kubectl scale deployment php-apache --replicas=1
```

---

## Step 1: Install KEDA with Helm

KEDA adds custom resource definitions (CRDs) like `ScaledObject` to your cluster. Install KEDA using Helm:

```bash
helm repo add kedacore https://kedacore.github.io/charts
helm repo update
helm install keda kedacore/keda --namespace keda --create-namespace
```

Verify the installation:
```bash
kubectl get pods -n keda
kubectl get apiservice v1beta1.external.metrics.k8s.io
```
*(Ensure all pods are in `Running` state and the API service reports `True` under `AVAILABLE`).*

---

## Step 2: Reactive Baseline (`keda-cpu.yaml`)

First, deploy a reactive baseline using KEDA's native `cpu` trigger. Save the following configuration as `keda-cpu.yaml`:

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: php-apache-cpu
spec:
  scaleTargetRef:
    name: php-apache
  minReplicaCount: 1
  maxReplicaCount: 10
  advanced:
    horizontalPodAutoscalerConfig:
      behavior:
        scaleDown:
          stabilizationWindowSeconds: 60
  triggers:
    - type: cpu
      metricType: Utilization
      metadata:
        value: "50"
```

Apply and verify:
```bash
kubectl apply -f keda-cpu.yaml
kubectl get scaledobject
kubectl get hpa
```

---

## Step 3: Deploy the Forecaster

### 1. The Forecaster Code (`forecaster.py`)
Save the following script as `forecaster.py`. It samples active pod CPU usage via the Kubernetes metrics API, applies linear regression, and serves predictions over HTTP:

```python
import json
import ssl
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

# ---- Settings ----
NAMESPACE = "default"
APP_LABEL = "app=php-apache"
SAMPLE_EVERY = 15      # Seconds between readings
KEEP = 8               # Remember last 8 readings (~2 minutes)
LOOK_AHEAD = 30        # Seconds into the future to predict

# ---- Kubernetes Metrics API Endpoint ----
SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount/"
URL = (
    "https://kubernetes.default.svc/apis/metrics.k8s.io/v1beta1/namespaces/"
    + NAMESPACE
    + "/pods?labelSelector="
    + urllib.parse.quote(APP_LABEL)
)

history = []
latest = {"current": 0, "predicted": 0}

def to_millicores(text):
    if text.endswith("n"):
        return int(text[:-1]) / 1_000_000
    if text.endswith("u"):
        return int(text[:-1]) / 1_000
    if text.endswith("m"):
        return float(text[:-1])
    return float(text) * 1000

def read_total_cpu():
    token = open(SA_DIR + "token").read()
    request = urllib.request.Request(URL, headers={"Authorization": "Bearer " + token})
    context = ssl.create_default_context(cafile=SA_DIR + "ca.crt")
    data = json.load(urllib.request.urlopen(request, context=context, timeout=5))
    total = 0.0
    for pod in data["items"]:
        for container in pod["containers"]:
            total += to_millicores(container["usage"]["cpu"])
    return total

def predict(readings, steps_ahead):
    n = len(readings)
    if n < 2:
        return readings[-1] if readings else 0.0
    mean_x = (n - 1) / 2
    mean_y = sum(readings) / n
    slope = sum((x - mean_x) * (y - mean_y) for x, y in enumerate(readings)) / sum(
        (x - mean_x) ** 2 for x in range(n)
    )
    line_at_end = mean_y + slope * ((n - 1) - mean_x)
    return max(0.0, line_at_end + slope * steps_ahead)

def keep_learning():
    while True:
        try:
            cpu = read_total_cpu()
            history.append(cpu)
            del history[:-KEEP]
            guess = predict(history, LOOK_AHEAD / SAMPLE_EVERY)
            latest["current"] = round(cpu)
            latest["predicted"] = round(guess)
            print("now=%dm predicted=%dm" % (latest["current"], latest["predicted"]), flush=True)
        except Exception as error:
            print("could not read metrics:", error, flush=True)
        time.sleep(SAMPLE_EVERY)

class Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "current_cpu_millicores": latest["current"],
            "predicted_cpu_millicores": latest["predicted"],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    threading.Thread(target=keep_learning, daemon=True).start()
    HTTPServer(("0.0.0.0", 8080), Answer).serve_forever()
```

### 2. Kubernetes Manifests (`forecaster.yaml`)
Create the ConfigMap from the Python file:
```bash
kubectl create configmap forecaster-code --from-file=forecaster.py
```

Save the deployment, service, and RBAC permissions as `forecaster.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: forecaster
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: read-pod-metrics
rules:
- apiGroups: ["metrics.k8s.io"]
  resources: ["pods"]
  verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: forecaster-reads-metrics
subjects:
- kind: ServiceAccount
  name: forecaster
roleRef:
  kind: Role
  name: read-pod-metrics
  apiGroup: rbac.authorization.k8s.io
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: forecaster
spec:
  replicas: 1
  selector:
    matchLabels:
      app: forecaster
  template:
    metadata:
      labels:
        app: forecaster
    spec:
      serviceAccountName: forecaster
      containers:
      - name: forecaster
        image: python:3.12-slim
        command: ["python", "-u", "/app/forecaster.py"]
        ports:
        - containerPort: 8080
        volumeMounts:
        - name: code
          mountPath: /app
      volumes:
      - name: code
        configMap:
          name: forecaster-code
---
apiVersion: v1
kind: Service
metadata:
  name: forecaster
spec:
  selector:
    app: forecaster
  ports:
  - port: 8080
```

Apply and test the forecaster deployment:
```bash
kubectl apply -f forecaster.yaml
kubectl logs deployment/forecaster --tail=5
```

---

## Step 4: Scale on Predictions (`keda-predictive.yaml`)

Switch from reactive scaling to predictive scaling by using KEDA's `metrics-api` trigger, pointing it to the forecaster service.

Save this configuration as `keda-predictive.yaml`:

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: php-apache-predictive
spec:
  scaleTargetRef:
    name: php-apache
  minReplicaCount: 1
  maxReplicaCount: 10
  pollingInterval: 15
  advanced:
    horizontalPodAutoscalerConfig:
      behavior:
        scaleDown:
          stabilizationWindowSeconds: 60
  triggers:
    - type: metrics-api
      metadata:
        url: "http://forecaster.default.svc:8080/predict"
        valueLocation: "predicted_cpu_millicores"
        targetValue: "100"
```

Switch the ScaledObjects:
```bash
kubectl delete -f keda-cpu.yaml
kubectl apply -f keda-predictive.yaml
kubectl get scaledobject
kubectl get hpa
```

---

## Step 5: Traffic Generator (`load-ramp.yaml`)

To visualize the difference between reactive and predictive scaling, deploy a gradual load ramp. Save the following manifest as `load-ramp.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: load-ramp
spec:
  replicas: 0
  selector:
    matchLabels:
      app: load-ramp
template:
  metadata:
    labels:
      app: load-ramp
  spec:
    containers:
    - name: busybox
      image: busybox:1.28
      command: ["/bin/sh", "-c", "while sleep 0.01; do wget -q -O- http://php-apache; done"]
```

Apply the load generator:
```bash
kubectl apply -f load-ramp.yaml
```

---

## Running and Comparing Tests

### Run 1: Reactive Baseline
1. **Window 1 (Recorder):** Track wanted replicas:
   ```bash
   while true; do echo "$(date +%T) pods wanted: $(kubectl get deployment php-apache -o jsonpath='{.spec.replicas}')"; sleep 5; done
   ```
2. **Window 2 (Pods):** Monitor pod status changes:
   ```bash
   kubectl get pods -w
   ```
3. **Window 3 (Ramp):** Execute the traffic ramp:
   ```bash
   for n in 1 2 3 4; do kubectl scale deployment load-ramp --replicas=$n; sleep 30; done; sleep 120
   kubectl scale deployment load-ramp --replicas=0
   ```

### Run 2: Predictive Scaling
Reset your environment between runs:
```bash
kubectl scale deployment load-ramp --replicas=0
kubectl delete scaledobject --all --ignore-not-found
kubectl scale deployment php-apache --replicas=1
kubectl apply -f keda-predictive.yaml
```

Repeat the 3 terminal windows as above, but in **Window 2**, monitor forecaster predictions instead:
```bash
kubectl logs -f deployment/forecaster
```

*Observation:* You will notice that during the predictive run, KEDA initiates pod scaling earlier during the traffic ramp compared to the reactive approach, effectively mitigating traffic-spike latency.

---

## Cleanup Commands

Run the following blocks sequentially to cleanly tear down lab components while preserving underlying cluster functionality:

```bash
# 1. Remove ScaledObjects
kubectl delete scaledobject --all --ignore-not-found

# 2. Remove application workloads and helpers
kubectl delete deployment load-ramp forecaster --ignore-not-found
kubectl delete service forecaster --ignore-not-found
kubectl delete configmap forecaster-code --ignore-not-found
kubectl delete serviceaccount forecaster --ignore-not-found
kubectl delete role read-pod-metrics --ignore-not-found
kubectl delete rolebinding forecaster-reads-metrics --ignore-not-found

# 3. Uninstall KEDA
helm uninstall keda --namespace keda
kubectl delete namespace keda

# 4. Remove KEDA Custom Resource Definitions
kubectl get crd -o name | grep keda.sh | xargs kubectl delete --ignore-not-found
```