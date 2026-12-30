# Laboratory Setup and Reproduction Guide

## 1. Scope

This guide describes how to reproduce the AI Infrastructure
& Diagnostics Lab in an isolated Linux environment.

The laboratory is intended for educational infrastructure
engineering experiments, not production deployment.

Native, Docker, and Kubernetes deployment modes should
be operated separately on memory-constrained systems.

## 2. Tested Environment

| Component | Configuration |
|---|---|
| Host processor | Apple M2 |
| Host memory | 8 GB |
| Virtualization | UTM with Apple Virtualization |
| Guest OS | Ubuntu Server 24.04.5 LTS |
| Guest architecture | ARM64 |
| Guest CPUs | 2 vCPUs |
| Guest memory | 2 GiB |
| Guest storage | 30 GiB virtual disk |
| Guest swap | Approximately 2 GiB |
| Native Python | 3.12.3 |
| Docker Engine | 29.10.2 |
| Kubernetes | K3s v1.37.4+k3s1 |

Other environments may work but were not experimentally
validated.

## 3. Linux Preparation

Provision an isolated Ubuntu virtual machine with a
private network connection.

Install the required Linux packages:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip curl openssh-server
```

Clone the repository using its published Git URL and
enter the repository directory.

Run application commands from the repository root.

### Remote Administration

Generate a dedicated SSH key on the host computer:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/ai-infra-lab
```

Use a passphrase and install the public key for the
authorized guest account.

Verify key-based authentication before disabling
password authentication.

The laboratory SSH configuration used:

```text
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
```

Validate the effective configuration before applying
changes:

```bash
sudo sshd -t
sudo sshd -T
```

Keep an existing authenticated session and VM console
available during SSH configuration changes.

Never publish private keys, credentials, or raw
configuration files containing sensitive information.

## 4. Native Application Setup

Create a Python virtual environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

The pinned dependency versions reflect the tested
laboratory environment.

### Model Training

Generate the local model artifact:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
.venv/bin/python -m app.train
```

The training implementation uses:

- 5,000 approximately balanced synthetic samples.
- Five infrastructure telemetry features.
- Healthy, degraded, and critical classifications.
- Stratified 80/20 training and testing split.
- Random seed 42.
- Random Forest with 50 trees and maximum depth 6.
- Single-job model execution.

The generated artifact is stored at:

    app/model.joblib

The artifact is excluded from version control.

Only load trusted, locally generated Joblib artifacts.
Deserializing untrusted artifacts can execute arbitrary code.

The model learns synthetic threshold-based labels and
is not validated for real-world infrastructure diagnosis.

### Automated Tests

```bash
.venv/bin/python -m pytest tests/test_api.py -q
```

The recorded native test execution passed all eight tests.

A non-blocking Starlette dependency deprecation warning
was observed in the tested environment.

### Start Native Inference

Ensure Docker and Kubernetes workloads are stopped.

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
.venv/bin/python -m uvicorn app.main:app \
--host 127.0.0.1 --port 8000
```

Keep this process running in a dedicated terminal.

The native service is bound to the VM loopback interface.

## 5. API Validation

From a second terminal, check application health:

```bash
curl -fsS http://127.0.0.1:8000/health
```

Expected response:

```json
{
  "status": "healthy",
  "model_loaded": true,
  "model_version": "1.0.0"
}
```

Submit a synthetic telemetry sample:

```bash
curl -fsS -X POST http://127.0.0.1:8000/predict \
-H 'Content-Type: application/json' \
-d '{"cpu":20,"memory":30,"disk":40,"latency":50,"error_rate":0.5}'
```

Expected classification: healthy.

The response also contains prediction confidence,
model version, and measured inference duration.

Inference duration varies between requests.

### Input Schema

| Feature | Interpretation | Accepted range |
|---|---|---|
| cpu | CPU utilization (%) | 0-100 |
| memory | Memory utilization (%) | 0-100 |
| disk | Disk utilization (%) | 0-100 |
| latency | Request latency (ms) | Non-negative, finite |
| error_rate | Error rate (%) | 0-100 |

Unexpected fields are rejected.

These inputs are supplied telemetry values, not automatic
measurements of the host infrastructure.

## 6. Docker Deployment

Install Docker Engine using the official Ubuntu
installation instructions:

https://docs.docker.com/engine/install/ubuntu/

The laboratory uses administrative sudo access rather
than granting unrestricted Docker group membership.

Stop the native application before starting Docker.

Start the required runtime services:

```bash
sudo systemctl start containerd.service
sudo systemctl start docker.service
```

Build the image:

```bash
sudo docker build -t ai-infra-lab:1.0.0 .
```

The Dockerfile installs pinned dependencies, trains the
model, and configures a non-root application user.

Run the container:

```bash
sudo docker run -d \
--name ai-inference \
--memory=512m \
--cpus=1 \
-p 127.0.0.1:8000:8000 \
ai-infra-lab:1.0.0
```

The application listens on all interfaces inside the
container, while the published host port is restricted
to the VM loopback interface.

Inspect container state:

```bash
sudo docker ps
sudo docker logs ai-inference
sudo docker inspect ai-inference
sudo docker stats --no-stream ai-inference
```

Wait for the container to become healthy before
executing the API validation commands.

Run containerized tests:

```bash
sudo docker exec ai-inference \
python -m pytest tests/test_api.py -q
```

The recorded containerized test execution passed all
eight tests.

The Docker base image uses a mutable Python tag.
A future rebuild may therefore differ from the original
experimental image despite pinned Python dependencies.

## 7. Kubernetes Deployment

The laboratory uses a single-node K3s cluster.

Official installation documentation:

https://docs.k3s.io/installation

The tested configuration disabled unnecessary packaged
components to reduce resource consumption.

For a new dedicated laboratory installation, configure:

    /etc/rancher/k3s/config.yaml

Example configuration:

```yaml
node-name: ai-infra-lab
write-kubeconfig-mode: "0600"
disable:
  - traefik
  - servicelb
  - metrics-server
  - local-storage
```

Use the official K3s installation procedure and select
the tested release when reproducing the original setup.

Do not apply these settings to an existing shared or
production cluster without reviewing their impact.

### Export the Application Image

While Docker is available:

```bash
sudo docker save \
-o /tmp/ai-infra-lab-1.0.0.tar \
ai-infra-lab:1.0.0
```

Stop the Docker workload and standalone runtime:

```bash
sudo docker stop ai-inference
sudo systemctl stop docker.socket
sudo systemctl stop docker.service
sudo systemctl stop containerd.service
```

Start K3s:

```bash
sudo systemctl start k3s.service
```

Verify cluster readiness:

```bash
sudo k3s kubectl get nodes
sudo k3s kubectl get --raw='/readyz'
```

Import the image into the K3s container runtime:

```bash
sudo k3s ctr images import /tmp/ai-infra-lab-1.0.0.tar
sudo k3s ctr images list
```

The deployment uses imagePullPolicy: Never, so the
required image must already exist in the node runtime.

### Deploy the Application

```bash
sudo k3s kubectl apply -f infra/kubernetes.yaml
sudo k3s kubectl rollout status deployment/ai-inference
sudo k3s kubectl get pods
sudo k3s kubectl get services
```

The manifest configures:

- One application replica.
- ClusterIP service.
- CPU request of 100m and limit of one CPU.
- Memory request of 128 MiB and limit of 384 MiB.
- Startup, readiness, and liveness probes.
- Non-root application identity.
- Disabled privilege escalation.
- Dropped Linux capabilities.
- Disabled automatic service account token mounting.

### Validate the Kubernetes Service

Discover the service address dynamically:

```bash
SERVICE_IP=$(sudo k3s kubectl get service ai-inference \
-o jsonpath='{.spec.clusterIP}')

curl -fsS "http://${SERVICE_IP}:8000/health"
```

Submit a prediction:

```bash
curl -fsS -X POST "http://${SERVICE_IP}:8000/predict" \
-H 'Content-Type: application/json' \
-d '{"cpu":20,"memory":30,"disk":40,"latency":50,"error_rate":0.5}'
```

The official Kubernetes benchmark accessed the ClusterIP
service directly from the laboratory VM.

No public ingress or external load balancer is required.

## 8. Infrastructure Diagnostics

The diagnostic utility uses Python standard-library
modules and system inspection commands.

Inspect the available options:

```bash
python3 scripts/diagnostics.py --help
```

Native diagnostics:

```bash
python3 scripts/diagnostics.py --mode native
```

Docker diagnostics:

```bash
sudo python3 scripts/diagnostics.py --mode docker
```

Kubernetes diagnostics:

```bash
sudo python3 scripts/diagnostics.py --mode kubernetes
```

An explicit health endpoint can be supplied using
the --health-url argument.

Diagnostic exit codes:

| Code | Meaning |
|---|---|
| 0 | Healthy checks with intentional skips permitted |
| 1 | Warning or unexpected skipped check |
| 2 | Failed check or report export failure |

The utility supports optional JSON evidence export.

Create a local evidence directory:

```bash
mkdir -p evidence
```

Example native report export:

```bash
python3 scripts/diagnostics.py \
--mode native \
--json-output evidence/native_diagnostics.json
```

The output file must not already exist.

Raw diagnostic reports may contain private infrastructure
identifiers and should be reviewed before publication.

The committed results directory contains sanitized
diagnostic evidence from the original experiments.

## 9. Performance Benchmarking

Inspect benchmark options:

```bash
python3 scripts/benchmark.py --help
```

Create a separate directory for reproduction results:

```bash
mkdir -p evidence/reproduction
```

Do not overwrite the original experimental evidence
stored in results/.

### Native Benchmark

```bash
python3 scripts/benchmark.py \
--mode native \
--url http://127.0.0.1:8000/predict \
--warmup 20 \
--requests 300 \
--runs 3 \
--timeout 5 \
--output-dir evidence/reproduction
```

### Docker Benchmark

```bash
python3 scripts/benchmark.py \
--mode docker \
--url http://127.0.0.1:8000/predict \
--warmup 20 \
--requests 300 \
--runs 3 \
--timeout 5 \
--output-dir evidence/reproduction
```

### Kubernetes Benchmark

With SERVICE_IP set to the current service address:

```bash
python3 scripts/benchmark.py \
--mode kubernetes \
--url "http://${SERVICE_IP}:8000/predict" \
--warmup 20 \
--requests 300 \
--runs 3 \
--timeout 5 \
--output-dir evidence/reproduction
```

Execute each benchmark only while its corresponding
deployment environment is active.

The benchmark records request-level measurements and
aggregate statistics.

Each environment produces 900 measured requests.
Warm-up requests are excluded from the official results.

The workload uses sequential requests with concurrency
of one and balanced synthetic input classifications.

These experiments do not establish maximum concurrent
serving capacity.

The output files must not already exist.

### Resource Inspection

Collect resource snapshots before and after benchmarks:

```bash
free -m
uptime
vmstat 1 5
df -h /
```

Inspect application processes and their resident memory:

```bash
ps -eo pid,user,rss,comm,args
```

Use process RSS consistently when comparing application
memory across deployment modes.

Container memory accounting and process RSS are not
interchangeable measurements.

Original findings are documented in:

    docs/benchmark_analysis.md
    results/resource_snapshots.csv

## 10. Controlled Incident Investigations

The laboratory includes four documented investigations:

1. Linux configuration access failure.
2. Container connectivity failure.
3. Inference container startup failure.
4. Kubernetes readiness probe failure.

Investigation evidence, root causes, remediation,
recovery verification, and limitations are documented in:

    docs/incident_reports.md

Fault reproduction should only be attempted in a
dedicated, disposable laboratory environment.

Do not inject faults into shared or production systems.

## 11. Runtime Cleanup

### Native Application

Stop the foreground Uvicorn process using Ctrl+C.

### Docker

Stop the application container and runtime services:

```bash
sudo docker stop ai-inference
sudo systemctl stop docker.socket
sudo systemctl stop docker.service
sudo systemctl stop containerd.service
```

The stopped container can be retained for later reuse.

### Kubernetes

On the dedicated laboratory VM:

```bash
sudo systemctl stop k3s.service
sudo /usr/local/bin/k3s-killall.sh
```

The K3s killall utility stops residual containers and
cleans runtime networking while preserving cluster data.

It is not the K3s uninstallation utility.

Do not run it on shared or production infrastructure.

### Final Runtime Verification

```bash
systemctl is-active containerd.service docker.socket docker.service k3s.service

ps -eo pid,comm,args | grep -E 'dockerd|containerd|k3s|uvicorn' | grep -v grep

sudo ss -ltnp 'sport = :8000'

free -m
```

Verify that installed runtime services are inactive,
no residual workloads remain, and port 8000 is available.

The original constrained laboratory disabled automatic
startup of Docker, its socket, standalone containerd,
and K3s to prevent unnecessary resource consumption.

On a dedicated VM where these services are installed:

```bash
sudo systemctl disable docker.service docker.socket containerd.service k3s.service
```

This is a laboratory-specific policy, not a general
recommendation for production infrastructure.

When all work is saved, shut down the VM:

```bash
sudo shutdown -h now
```

## 12. Reproducibility and Security Limitations

- The Docker base image tag is mutable.
- Dependency availability may change over time.
- Docker includes testing dependencies.
- Native inference was executed under the lab admin user.
- The API does not implement production authentication
  or transport security.
- The application uses synthetic infrastructure labels.
- Deployment environments differ in resource constraints,
  networking paths, and Python patch versions.
- Benchmark measurements are specific to the tested VM.
- Diagnostic summaries include sanitized transcriptions.
- Physical hardware investigations were conceptual.
- GPU accelerator administration was not experimentally
  validated.
- Multi-node orchestration and production service-level
  objectives were outside the laboratory scope.

The repository provides a reproducible experimental
workflow rather than a production infrastructure platform.

## Reproduce the technical report

From the repository root, use a separate Python 3.12 environment.

```bash
python3.12 -m venv .report-venv
.report-venv/bin/python -m pip install -r requirements-report.txt
.report-venv/bin/python -m ipykernel install --sys-prefix --name ai-infra-report --display-name "Python (AI Infrastructure Report)"
```

Skip execution to publish the saved results directly. To refresh the analysis
from existing evidence, run the following on Linux. The client shuts down
its kernel on exit and the temporary directory isolates IPC sockets.
The notebook is written only after successful execution.

```bash
.report-venv/bin/python - <<'PY'
from tempfile import TemporaryDirectory
import nbformat
from nbclient import NotebookClient
from traitlets.config import Config

path = "technical_report.ipynb"
book = nbformat.read(path, as_version=4)
with TemporaryDirectory(dir="/tmp") as tmp:
    config = Config()
    config.AsyncKernelManager.transport = "ipc"
    config.AsyncKernelManager.ip = tmp + "/report"
    client = NotebookClient(book, config=config, timeout=120)
    client.execute()
nbformat.validate(book)
nbformat.write(book, path)
PY
```

Generate the offline HTML from the trusted, executed notebook.

```bash
.report-venv/bin/python scripts/export_report.py
```

The README and notebook use `assets/architecture_diagram.png`. The exporter
embeds this Canva illustration automatically and falls back to the original
technical reference, `assets/architecture.svg`, if the PNG is absent.
Rerun the exporter after replacing the PNG to refresh the embedded image.

Open `technical_report.html` in Chrome. Print to **Save as PDF** with
A4 portrait, default margins, 100% scale, background graphics enabled
and browser headers and footers disabled. Review the preview after
replacing the illustration.
