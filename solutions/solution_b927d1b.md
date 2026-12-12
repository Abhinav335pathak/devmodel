# CS305E: AI Powered CI/CD & Containerization - End Semester Examination Solution Document

Below is the complete, comprehensive solution for the sample paper. All files are structured according to the directory layout specified in the instructions (inside a roll number folder, with `mcq.txt` and folders `q1`, `q2`, and `q3`).

---

## Section A: Multiple Choice Questions (`mcq.txt`)

Save the following answers in `mcq.txt`, one per line:

```text
1-b
2-c
3-a
4-d
5-a
6-c
7-b
8-d
9-a
10-b
11-c
12-a
13-d
14-b
15-c
16-d
17-c
18-b
19-a
20-d
```

---

## Section B: Practical Tasks

### Q1. Docker: Containerise the App

#### (a) `q1/Dockerfile`
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
RUN useradd -u 1000 appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 5000
CMD ["python", "app.py"]
```

#### (b) `q1/.dockerignore`
```text
__pycache__/
*.pyc
.git/
.env
venv/
```

#### (c) `q1/docker-compose.yml`
```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8080:5000"
    environment:
      - REDIS_HOST=redis
      - APP_MESSAGE=Welcome
    depends_on:
      - redis
    networks:
      - appnet

  redis:
    image: redis:7-alpine
    volumes:
      - redis-data:/data
    networks:
      - appnet

volumes:
  redis-data:

networks:
  appnet:
```

#### (d) `q1/commands.txt`
```text
docker build -t student/visit-app:1.0 .
docker run -d --name visit -p 8080:5000 student/visit-app:1.0
docker logs visit
docker push student/visit-app:1.0
docker compose up -d
```

---

### Q2. Kubernetes Basics: Deploy the App

#### (a) `q2/configmap.yaml`
```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: visit-config
data:
  APP_MESSAGE: Welcome
  REDIS_HOST: redis
```

#### (b) `q2/deployment.yaml`
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: visit-app
  labels:
    app: visit-app
spec:
  replicas: 3
  selector:
    matchLabels:
      app: visit-app
  template:
    metadata:
      labels:
        app: visit-app
    spec:
      containers:
      - name: web
        image: student/visit-app:1.0
        ports:
        - containerPort: 5000
        envFrom:
        - configMapRef:
            name: visit-config
```

#### (c) `q2/service.yaml`
```yaml
apiVersion: v1
kind: Service
metadata:
  name: visit-svc
spec:
# Fix 1: Change Service type from ClusterIP to NodePort to support external nodePort mapping
  type: NodePort
  selector:
# Fix 2: Correct selector label from 'visitapp' to 'visit-app' to match Deployment labels
    app: visit-app
  ports:
    - port: 80
# Fix 3: Change targetPort from 8080 to 5000 since the container listens on port 5000
      targetPort: 5000
      nodePort: 30080
```

#### (d) `q2/commands.txt`
```text
kubectl apply -f .
kubectl get pods
kubectl scale deployment visit-app --replicas=5
kubectl rollout undo deployment/visit-app
```

---

### Q3. Advanced Kubernetes: Self-Healing and Scaling

#### (a) to (c) `q3/deployment.yaml`
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: visit-app
  labels:
    app: visit-app
spec:
  replicas: 3
  # (c) Zero-downtime update: Rolling update strategy with maxSurge 1 and maxUnavailable 0
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: visit-app
  template:
    metadata:
      labels:
        app: visit-app
    spec:
      containers:
      - name: web
        image: student/visit-app:1.0
        ports:
        - containerPort: 5000
        envFrom:
        - configMapRef:
            name: visit-config
        # (b) Resource requests and limits
        resources:
          requests:
            cpu: "100m"
            memory: "128Mi"
          limits:
            cpu: "250m"
            memory: "256Mi"
        # (a) Self-healing: Liveness and Readiness probes
        livenessProbe:
          httpGet:
            path: /health
            port: 5000
          initialDelaySeconds: 10
          periodSeconds: 5
        readinessProbe:
          httpGet:
            path: /health
            port: 5000
          initialDelaySeconds: 5
          periodSeconds: 5
```

#### (d) `q3/hpa.yaml`
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: visit-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: visit-app
  minReplicas: 2
  maxReplicas: 8
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

#### (e) `q3/scaledobject.yaml`
```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: report-scaler
spec:
  scaleTargetRef:
    name: report-worker
  minReplicaCount: 1
  maxReplicaCount: 10
  triggers:
    - type: cron
      metadata:
        timezone: Asia/Kolkata
        start: "0 9 * * *"
        end: "0 17 * * *"
        desiredReplicas: "5"
```

#### (f) Helm Configuration (`q3/`)

1. **`q3/values.yaml`**:
```yaml
replicaCount: 3
imageTag: "1.0"
```

2. **`q3/helm.txt`**:
```text
replicas: {{ .Values.replicaCount }}
image: student/visit-app:{{ .Values.imageTag }}
helm install visit ./visit-chart
```