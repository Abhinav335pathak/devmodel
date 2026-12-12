# Kubernetes Lab Assignment: CampusEats Rollout - Solution Document

**Role:** DevOps Intern at CampusEats  
**Cluster:** Local Docker Desktop Kubernetes Cluster  
**Naming Convention:** Replace `NNN` with the last 3 digits of your roll number (e.g., `472`). In the examples below, assume `NNN = 472`.

---

## Ticket 1: Cluster readiness check

### Step-by-Step Instructions & Commands

1. **Enable Kubernetes in Docker Desktop:**
   * Open Docker Desktop $\rightarrow$ Settings $\rightarrow$ Kubernetes $\rightarrow$ Check **Enable Kubernetes** $\rightarrow$ Apply & Restart.
   * Wait until the status icon in the bottom-left/menu bar turns green (Running).

2. **Show the client and server versions:**
   ```bash
   kubectl version
   ```

3. **List all contexts and make `docker-desktop` the active one:**
   ```bash
   kubectl config get-contexts
   kubectl config use-context docker-desktop
   ```

4. **List the nodes, then show the node's wide listing and its full description:**
   ```bash
   kubectl get nodes
   kubectl get nodes -o wide
   kubectl describe node docker-desktop
   ```

---

## Ticket 2: Smoke test with a bare pod

### Step-by-Step Instructions & Commands

1. **Run a pod named `ce-smoke-472` from the `nginx` image:**
   ```bash
   kubectl run ce-smoke-472 --image=nginx
   ```

2. **Confirm it is Running, then list everything in the namespace:**
   ```bash
   kubectl get pods
   kubectl get all
   ```

3. **Forward local port 8080 to port 80 of the pod:**
   * *(Open Terminal 2)*
   ```bash
   kubectl port-forward pod/ce-smoke-472 8080:80
   ```
   * *(Open Terminal 3 or browser/PowerShell)* Fetch the page:
   ```bash
   # On Windows PowerShell:
   curl.exe http://localhost:8080
   # On Linux/macOS:
   curl http://localhost:8080
   ```

4. **Stop the forward, delete the pod, then list everything in the namespace again:**
   * Stop port-forwarding using `Ctrl + C` in Terminal 2.
   ```bash
   kubectl delete pod ce-smoke-472
   kubectl get all
   ```

---

## Ticket 3: Deployments and self-healing

### Step-by-Step Instructions & Commands

1. **Create a deployment `ce-web-472` from `nginx` with 3 replicas:**
   ```bash
   kubectl create deployment ce-web-472 --image=nginx --replicas=3
   ```

2. **Create a deployment `ce-menu-472` from `httpd` with the default replica count:**
   ```bash
   kubectl create deployment ce-menu-472 --image=httpd
   ```

3. **List the pods with their node and pod IP:**
   ```bash
   kubectl get pods -o wide
   ```

4. **For `ce-menu-472`, print the YAML and the full description:**
   ```bash
   kubectl get deployment ce-menu-472 -o yaml
   kubectl describe deployment ce-menu-472
   ```

5. **Start two watchers, then delete one `ce-web-472` pod:**
   * *(Terminal 2 - Watch Pods)*
     ```bash
     kubectl get pods -w
     ```
   * *(Terminal 3 - Watch Events)*
     ```bash
     kubectl get events -w
     ```
   * *(Terminal 1 - Delete a web pod)*: First list pods to pick one:
     ```bash
     kubectl get pods
     kubectl delete pod ce-web-472-<random-hash>
     ```

6. **When the pod count is back to 3, list pods with IPs and list events:**
   ```bash
   kubectl get pods -o wide
   kubectl get events
   ```

---

## Ticket 4: Expose the app

### Step-by-Step Instructions & Commands

1. **Expose `ce-web-472` as a ClusterIP service named `ce-clusterip-472` on port 80:**
   ```bash
   kubectl expose deployment ce-web-472 --name=ce-clusterip-472 --port=80 --type=ClusterIP
   kubectl get service ce-clusterip-472
   kubectl get endpoints ce-clusterip-472
   ```
   *(Note down the Cluster IP from the output).*

2. **Start a helper pod `ce-tester-472` from `curlimages/curl` and wait until Ready:**
   ```bash
   kubectl run ce-tester-472 --image=curlimages/curl --restart=Never -- sleep 3600
   kubectl get pod ce-tester-472 -w
   ```
   *(Wait until STATUS shows `Running` / Ready).*

3. **From inside the helper pod, fetch the page using the service name:**
   ```bash
   kubectl exec -it ce-tester-472 -- curl http://ce-clusterip-472
   ```

4. **From your laptop, fetch the page using the cluster IP with a 3-second time limit:**
   ```bash
   # Replace <CLUSTER_IP> with the actual ClusterIP noted in Step 1
   curl.exe --max-time 3 http://<CLUSTER_IP>
   ```

5. **Expose `ce-web-472` as a NodePort service named `ce-nodeport-472` on port 80:**
   ```bash
   kubectl expose deployment ce-web-472 --name=ce-nodeport-472 --port=80 --type=NodePort
   kubectl get service ce-nodeport-472
   ```
   *(Note the assigned NodePort, e.g., `31234`).*

6. **Fetch the page from localhost through node port, and from the helper pod through service name:**
   ```bash
   # From laptop:
   curl.exe http://localhost:<NODE_PORT>
   
   # From helper pod:
   kubectl exec -it ce-tester-472 -- curl http://ce-nodeport-472
   ```

7. **Delete one `ce-web-472` pod, then describe the ClusterIP service again:**
   ```bash
   kubectl delete pod <CHOOSE_ONE_CE-WEB-POD>
   kubectl describe service ce-clusterip-472
   ```
   *(Observe how endpoints automatically update when the pod IP changes).*

---

## Ticket 5: Incident, a release that will not start

### Step-by-Step Instructions & Commands

1. **Run the broken deployment:**
   ```bash
   kubectl create deployment ce-pay-472 --image=nginx:1.99.99
   ```

2. **Wait a minute, then list pods and note STATUS:**
   ```bash
   kubectl get pods
   ```
   *(Status will likely show `ImagePullBackOff` or `ErrImagePull`).*

3. **Describe the failing pod and read its Events section / namespace events:**
   ```bash
   kubectl describe pod ce-pay-472-<random-hash>
   kubectl get events
   ```

4. **Root cause analysis:**
   * The exact error message proving the cause (found in describe output):  
     `Failed to pull image "nginx:1.99.99": rpc error: code = Unknown desc = Error response from daemon: manifest for nginx:1.99.99 not found`

5. **Fix it by deleting the broken deployment and recreating it with a valid image:**
   ```bash
   kubectl delete deployment ce-pay-472
   kubectl create deployment ce-pay-472 --image=nginx
   ```

6. **Confirm the new pod is Running:**
   ```bash
   kubectl get pods
   ```

---

## Cleanup

### Step-by-Step Instructions & Commands

1. **Delete every object in the default namespace:**
   ```bash
   kubectl delete all --all
   ```

2. **List everything in the namespace again:**
   ```bash
   kubectl get all
   ```
   *(Verify that only `service/kubernetes` remains after a brief moment).*