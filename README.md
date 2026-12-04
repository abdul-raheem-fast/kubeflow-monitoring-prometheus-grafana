# Kubeflow Workloads Monitoring with Prometheus and Grafana

**MLOps Task 5** — M. Abdul Raheem | Roll No: 23L-0588 | Section: BCS-7A

A complete local setup that runs Kubeflow Pipelines on Kubernetes and monitors it with Prometheus, Grafana, and Alertmanager — all on a single laptop, no cloud account needed.

---

## What this does

- Spins up a single-node Kubernetes cluster with **kind**
- Deploys **Kubeflow Pipelines 2.18.3** in standalone mode
- Installs the **kube-prometheus-stack** Helm chart (Prometheus + Grafana + Alertmanager)
- Connects Prometheus to the KFP API server via a **ServiceMonitor**
- Runs a CPU-burning pipeline to generate real workload metrics
- Displays live metrics on a **4-panel Grafana dashboard**
- Fires a **PrometheusRule alert** when a pipeline step intentionally fails

---

## Repository structure

```
.
├── pipeline/
│   ├── load_pipeline.py        # KFP pipeline definition (burn_cpu + maybe_fail)
│   ├── load_pipeline.yaml      # Compiled pipeline uploaded to KFP UI
│   └── run_pipeline.py         # Helper to submit runs via KFP SDK
├── manifests/
│   ├── kfp-servicemonitor.yaml # ServiceMonitor — scrapes ml-pipeline:8888/metrics
│   └── kfp-alerts.yaml         # PrometheusRule — KubeflowPipelineStepFailed + KubeflowApiServerDown
├── dashboard/
│   └── kubeflow-pipelines-health.json  # Grafana dashboard export (import-ready)
├── screenshots/                # Evidence screenshots for every step
├── kind-config.yaml            # kind cluster configuration
└── README.md
```

---

## Prerequisites

| Tool | Purpose | Check |
|---|---|---|
| Docker | Runs cluster nodes | `docker version` |
| kind | Local Kubernetes cluster | `kind version` |
| kubectl | Talks to the cluster | `kubectl version --client` |
| Helm 3 | Installs monitoring stack | `helm version` |
| Python 3.9+ | Compiles the pipeline | `python3 --version` |

Minimum: **4 CPUs and 8 GB RAM** free for Docker.

---

## Step-by-step setup

### 1. Create the cluster

```bash
kind create cluster --name mlops-lab
kubectl config use-context kind-mlops-lab
kubectl get nodes
# Expected: mlops-lab-control-plane   Ready
kubectl get pods -n kube-system
# Wait until all pods are Running
```

### 2. Install Kubeflow Pipelines

```bash
export PIPELINE_VERSION=2.18.3

kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/cluster-scoped-resources?ref=$PIPELINE_VERSION"
kubectl wait --for condition=established --timeout=60s crd/applications.app.k8s.io
kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/env/platform-agnostic?ref=$PIPELINE_VERSION"

# Watch pods come up (takes 3–8 minutes)
kubectl get pods -n kubeflow -w

# Open the UI
kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80
```

KFP UI is now at **http://localhost:8080**

### 3. Install Prometheus and Grafana

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
  --set prometheus.prometheusSpec.podMonitorSelectorNilUsesHelmValues=false \
  --set prometheus.prometheusSpec.ruleSelectorNilUsesHelmValues=false

kubectl get pods -n monitoring
```

Open in separate terminals:

```bash
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

Get the Grafana admin password:

```bash
kubectl get secret -n monitoring monitoring-grafana \
  -o jsonpath="{.data.admin-password}" | base64 -d
```

| Service | URL | Credentials |
|---|---|---|
| Prometheus | http://localhost:9090 | — |
| Grafana | http://localhost:3000 | admin / `<decoded password>` |
| Alertmanager | http://localhost:9093 | — |

### 4. Run the load pipeline

Install the KFP SDK:

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install kfp
```

Compile the pipeline:

```bash
python pipeline/load_pipeline.py
# Outputs pipeline/load_pipeline.yaml
```

In the KFP UI at http://localhost:8080:
1. Go to **Pipelines → Upload pipeline** and select `pipeline/load_pipeline.yaml`
2. Create a **healthy run**: `burn_seconds=360`, `should_fail=false`
3. Create a **failing run** (Step 7): `burn_seconds=30`, `should_fail=true`

### 5. Connect Prometheus to Kubeflow

Verify the KFP API exposes metrics:

```bash
kubectl port-forward -n kubeflow svc/ml-pipeline 8888:8888 &
curl -s localhost:8888/metrics | head -20
kill %1
```

Label the service and apply the ServiceMonitor:

```bash
kubectl label svc ml-pipeline -n kubeflow monitoring=kfp-api
kubectl apply -f manifests/kfp-servicemonitor.yaml
```

Within ~1 minute, check Prometheus → **Status → Targets** for `kubeflow/kfp-api` with state **UP**.

Verify with PromQL:

```
up{namespace="kubeflow", service="ml-pipeline"}
# Should return 1
```

### 6. Build the Grafana dashboard

Import `dashboard/kubeflow-pipelines-health.json` via Grafana → **Dashboards → Import**, or build it manually with these four panels:

| Panel | Type | PromQL |
|---|---|---|
| CPU per pod | Time series | `sum(rate(container_cpu_usage_seconds_total{namespace="kubeflow",container!=""}[5m])) by (pod)` |
| Memory per pod | Time series | `sum(container_memory_working_set_bytes{namespace="kubeflow",container!=""}) by (pod)` |
| Pods by phase | Bar gauge | `sum(kube_pod_status_phase{namespace="kubeflow"}) by (phase)` |
| KFP API up | Stat | `up{namespace="kubeflow", service="ml-pipeline"}` |

Set the time range to **Last 30 minutes**. During the burn run, CPU peaks near **0.88 cores**.

### 7. Create and trigger the alert

```bash
kubectl apply -f manifests/kfp-alerts.yaml
```

In Prometheus → **Alerts**, both rules appear as **Inactive**.

Submit the failing run from Step 4 (`should_fail=true`). The `maybe_fail` pod enters Failed state. Watch the alert transition:

| State | When |
|---|---|
| Inactive | Before the failing run |
| Pending | Right after the pod fails |
| Firing | ~1 minute later (after the `for: 1m` period) |

The alert also appears in Alertmanager at http://localhost:9093.

---

## Results

| Check | Result |
|---|---|
| `kubectl get nodes` | `mlops-lab-control-plane` Ready |
| KFP API `/metrics` | HTTP 200, metrics visible |
| `up{namespace="kubeflow"}` | Returns `1` |
| Healthy run | Succeeded — run ID `b038e026` |
| Failing run | Failed as intended — run ID `adf30189` |
| `KubeflowPipelineStepFailed` | Firing after 1-minute `for` period |
| Alertmanager | Received alert as active |

---

## Screenshots

| Step | Screenshot |
|---|---|
| Cluster ready | ![](screenshots/step1-cluster-ready.png) |
| KFP pipeline uploaded | ![](screenshots/step4-kfp-pipeline-list.png) |
| Healthy run succeeded | ![](screenshots/step4-healthy-run-succeeded.png) |
| Prometheus targets UP | ![](screenshots/step5-prometheus-targets.png) |
| KFP up query = 1 | ![](screenshots/step5-kfp-up-query.png) |
| Grafana dashboard | ![](screenshots/step6-grafana-dashboard.png) |
| Alert firing | ![](screenshots/step7-alert-firing.png) |
| Alertmanager active | ![](screenshots/step7-alertmanager-active.png) |

---

## Troubleshooting

**MySQL pod stuck in Init or CrashLoopBackOff**
The MySQL PVC may have leftover files from a previous incomplete init. Create a fresh PVC, update the MySQL Deployment to use it, and delete the stuck pod so it reschedules.

**Pods stuck Pending**
Usually a resource constraint. Run `kubectl describe pod <name> -n kubeflow` and check Events. Ensure Docker has at least 4 CPUs and 8 GB RAM allocated.

**ServiceMonitor target not appearing**
Confirm the `monitoring=kfp-api` label is on the Service (`kubectl get svc ml-pipeline -n kubeflow --show-labels`) and that the port name matches (`http`). Prometheus Operator reconciles every ~30 seconds.

**Alert stays Pending and never fires**
The `for: 1m` duration requires the expression to be continuously true for a full minute. If the failed pod gets cleaned up before that, restart the failing run.

---

## Cleanup

```bash
kind delete cluster --name mlops-lab
```

This removes the cluster, all namespaces, and all data.
