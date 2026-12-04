<div align="center">

# 🔭 Kubeflow Workloads Monitoring
### with Prometheus · Grafana · Alertmanager

<br/>

![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white)
![Kubeflow](https://img.shields.io/badge/Kubeflow-Pipelines_2.18.3-00A3E0?style=for-the-badge&logo=kubeflow&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white)
![Helm](https://img.shields.io/badge/Helm_3-0F1689?style=for-the-badge&logo=helm&logoColor=white)
![Python](https://img.shields.io/badge/Python_3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

<br/>

*A complete local observability stack — no cloud account needed.*

</div>

---

## 📌 Overview

This project spins up a full MLOps observability stack on a **single laptop**:

- 🏗️ Single-node Kubernetes cluster via **kind**
- 🤖 **Kubeflow Pipelines 2.18.3** in standalone mode
- 📊 **kube-prometheus-stack** (Prometheus + Grafana + Alertmanager)
- 🔗 Prometheus scrapes the KFP API server via a **ServiceMonitor**
- 🔥 A CPU-burning pipeline generates real workload metrics
- 📈 Live metrics on a **4-panel Grafana dashboard**
- 🚨 A **PrometheusRule** fires when a pipeline step intentionally fails

---

## 🗂️ Repository Structure

```
.
├── pipeline/
│   ├── load_pipeline.py        # KFP pipeline (burn_cpu + maybe_fail)
│   ├── load_pipeline.yaml      # Compiled pipeline for KFP UI upload
│   └── run_pipeline.py         # Submit runs via KFP SDK
├── manifests/
│   ├── kfp-servicemonitor.yaml # ServiceMonitor — scrapes ml-pipeline:8888/metrics
│   └── kfp-alerts.yaml         # PrometheusRule — KubeflowPipelineStepFailed + KubeflowApiServerDown
├── dashboard/
│   └── kubeflow-pipelines-health.json  # Grafana dashboard (import-ready)
├── screenshots/                # Evidence screenshots for every step
├── kind-config.yaml            # kind cluster configuration
└── README.md
```

---

## ✅ Prerequisites

| Tool | Purpose | Verify |
|------|---------|--------|
| ![Docker](https://img.shields.io/badge/-Docker-2496ED?logo=docker&logoColor=white&style=flat-square) | Runs cluster nodes | `docker version` |
| ![kind](https://img.shields.io/badge/-kind-326CE5?logo=kubernetes&logoColor=white&style=flat-square) | Local Kubernetes cluster | `kind version` |
| ![kubectl](https://img.shields.io/badge/-kubectl-326CE5?logo=kubernetes&logoColor=white&style=flat-square) | Talks to the cluster | `kubectl version --client` |
| ![Helm](https://img.shields.io/badge/-Helm_3-0F1689?logo=helm&logoColor=white&style=flat-square) | Installs monitoring stack | `helm version` |
| ![Python](https://img.shields.io/badge/-Python_3.9+-3776AB?logo=python&logoColor=white&style=flat-square) | Compiles the pipeline | `python3 --version` |

> ⚠️ **Minimum resources:** 4 CPUs and 8 GB RAM free for Docker.

---

## 🚀 Step-by-Step Setup

### Step 1 — Create the Cluster

```bash
kind create cluster --name mlops-lab
kubectl config use-context kind-mlops-lab
kubectl get nodes
# Expected: mlops-lab-control-plane   Ready
kubectl get pods -n kube-system
```

📸 **Cluster ready:**

![Step 1 — Cluster Ready](screenshots/step1-cluster-ready.png)

---

### Step 2 — Install Kubeflow Pipelines

```bash
export PIPELINE_VERSION=2.18.3

kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/cluster-scoped-resources?ref=$PIPELINE_VERSION"
kubectl wait --for condition=established --timeout=60s crd/applications.app.k8s.io
kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/env/platform-agnostic?ref=$PIPELINE_VERSION"

# Watch pods come up (3–8 minutes)
kubectl get pods -n kubeflow -w

# Open the UI
kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80
```

> KFP UI → **http://localhost:8080**

---

### Step 3 — Install Prometheus & Grafana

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
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-alertmanager 9093:9093
```

Get the Grafana admin password:

```bash
kubectl get secret -n monitoring monitoring-grafana \
  -o jsonpath="{.data.admin-password}" | base64 -d
```

| Service | URL | Credentials |
|---------|-----|-------------|
| 🔥 Prometheus | http://localhost:9090 | — |
| 📊 Grafana | http://localhost:3000 | `admin` / `<decoded password>` |
| 🚨 Alertmanager | http://localhost:9093 | — |

---

### Step 4 — Run the Load Pipeline

```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install kfp

# Compile the pipeline
python pipeline/load_pipeline.py
# Outputs: pipeline/load_pipeline.yaml
```

In the KFP UI at **http://localhost:8080**:
1. **Pipelines → Upload pipeline** → select `pipeline/load_pipeline.yaml`
2. Create a **healthy run**: `burn_seconds=360`, `should_fail=false`
3. Create a **failing run**: `burn_seconds=30`, `should_fail=true`

📸 **Pipeline list & runs:**

| KFP UI | Healthy Run Succeeded |
|--------|-----------------------|
| ![Pipeline List](screenshots/step4-kfp-pipeline-list.png) | ![Healthy Run](screenshots/step4-healthy-run-succeeded.png) |

---

### Step 5 — Connect Prometheus to Kubeflow

Verify the KFP API exposes metrics:

```bash
kubectl port-forward -n kubeflow svc/ml-pipeline 8888:8888 &
curl -s localhost:8888/metrics | head -20
kill %1
```

Apply the ServiceMonitor:

```bash
kubectl label svc ml-pipeline -n kubeflow monitoring=kfp-api
kubectl apply -f manifests/kfp-servicemonitor.yaml
```

Within ~1 minute, check **Prometheus → Status → Targets** for `kubeflow/kfp-api` with state **UP**.

Verify with PromQL:
```promql
up{namespace="kubeflow", service="ml-pipeline"}
# Should return 1
```

📸 **Prometheus targets & KFP up query:**

| Prometheus Targets | KFP Up Query = 1 |
|--------------------|------------------|
| ![Prometheus Targets](screenshots/step5-prometheus-targets.png) | ![KFP Up Query](screenshots/step5-kfp-up-query.png) |

---

### Step 6 — Build the Grafana Dashboard

Import `dashboard/kubeflow-pipelines-health.json` via **Grafana → Dashboards → Import**, or build manually:

| Panel | Type | PromQL |
|-------|------|--------|
| CPU per pod | Time series | `sum(rate(container_cpu_usage_seconds_total{namespace="kubeflow",container!=""}[5m])) by (pod)` |
| Memory per pod | Time series | `sum(container_memory_working_set_bytes{namespace="kubeflow",container!=""}) by (pod)` |
| Pods by phase | Bar gauge | `sum(kube_pod_status_phase{namespace="kubeflow"}) by (phase)` |
| KFP API up | Stat | `up{namespace="kubeflow", service="ml-pipeline"}` |

> Set time range to **Last 30 minutes**. CPU peaks near **0.88 cores** during the burn run.

📸 **Live Grafana dashboard:**

![Grafana Dashboard](screenshots/step6-grafana-dashboard.png)

---

### Step 7 — Create & Trigger the Alert

```bash
kubectl apply -f manifests/kfp-alerts.yaml
```

Submit the failing run (`should_fail=true`). Watch the alert transition in **Prometheus → Alerts**:

| State | When |
|-------|------|
| ⚪ Inactive | Before the failing run |
| 🟡 Pending | Right after the pod fails |
| 🔴 Firing | ~1 minute later (after `for: 1m` period) |

📸 **Alert lifecycle & Alertmanager:**

| Alert Firing | Alertmanager Active |
|--------------|---------------------|
| ![Alert Firing](screenshots/step7-alert-firing.png) | ![Alertmanager Active](screenshots/step7-alertmanager-active.png) |

---

## 📊 Results Summary

| Check | Result |
|-------|--------|
| `kubectl get nodes` | `mlops-lab-control-plane` ✅ Ready |
| KFP API `/metrics` | ✅ HTTP 200, metrics visible |
| `up{namespace="kubeflow"}` | ✅ Returns `1` |
| Healthy run | ✅ Succeeded — run ID `b038e026` |
| Failing run | ✅ Failed as intended — run ID `adf30189` |
| `KubeflowPipelineStepFailed` | ✅ Firing after 1-minute `for` period |
| Alertmanager | ✅ Received alert as active |

---

## 🛠️ Troubleshooting

<details>
<summary><b>MySQL pod stuck in Init or CrashLoopBackOff</b></summary>

The MySQL PVC may have leftover files from a previous incomplete init. Create a fresh PVC, update the MySQL Deployment to use it, and delete the stuck pod so it reschedules.
</details>

<details>
<summary><b>Pods stuck Pending</b></summary>

Usually a resource constraint. Run `kubectl describe pod <name> -n kubeflow` and check Events. Ensure Docker has at least **4 CPUs and 8 GB RAM** allocated.
</details>

<details>
<summary><b>ServiceMonitor target not appearing</b></summary>

Confirm the `monitoring=kfp-api` label is on the Service:
```bash
kubectl get svc ml-pipeline -n kubeflow --show-labels
```
Also verify the port name matches (`http`). Prometheus Operator reconciles every ~30 seconds.
</details>

<details>
<summary><b>Alert stays Pending and never fires</b></summary>

The `for: 1m` duration requires the expression to be continuously true for a full minute. If the failed pod gets cleaned up before that, resubmit the failing run.
</details>

---

## 🧹 Cleanup

```bash
kind delete cluster --name mlops-lab
```

This removes the cluster, all namespaces, and all data.

---

<div align="center">

![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![Kubeflow](https://img.shields.io/badge/Kubeflow-00A3E0?style=flat-square&logo=kubeflow&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=flat-square&logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-F46800?style=flat-square&logo=grafana&logoColor=white)

</div>
