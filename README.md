# AI Infrastructure & Diagnostics Lab

**Vishal Srikanth** · Linux administration, inference deployment and incident investigation

**[Technical Report (PDF)](docs/technical_report.pdf)** · [Technical notebook](technical_report.ipynb) · [Incident reports](docs/incident_reports.md) · [Benchmark analysis](docs/benchmark_analysis.md)

## Project overview

How do you diagnose a service that passes its internal health check but cannot be reached through its published port? This lab investigates that failure and three others while comparing ways to operate the same CPU inference service on a constrained ARM64 virtual machine.

The engineering work covers host administration, network reachability, process health, deployment recovery and performance measurement. A Random Forest classifier supplies a repeatable workload by assigning synthetic telemetry to healthy, degraded or critical states.

## Key accomplishments

- Provisioned an ARM64 Ubuntu VM and configured key-based SSH with remote root login and password authentication disabled.
- Deployed the service natively, in Docker and on single-node Kubernetes. Automated system, runtime and HTTP checks with a Python diagnostic utility.
- Traced four controlled incidents to their causes and verified recovery at the affected layer.
- Validated **2,700 measured requests** with **zero failures** and **100% agreement** with expected synthetic labels.
- Documented setup, verification and cleanup, and built an executable report from the saved evidence.

## System architecture

![An Apple M2 host runs one ARM64 Ubuntu VM with three alternative inference deployments and shared diagnostic and benchmark tools.](assets/architecture_diagram.png)

*Architecture illustration designed in Canva by Vishal Srikanth.*

The VM had two vCPUs, 2 GiB of RAM and a 30 GiB virtual disk. Each benchmark used one deployment at a time.

## Technology stack

| Purpose | Technologies |
| --- | --- |
| Infrastructure and virtualization | Apple M2, UTM, Apple Virtualization, private NAT |
| Operating system and administration | Ubuntu Server 24.04.5 LTS, OpenSSH, Linux users, groups and file permissions |
| Containerization and orchestration | Docker, Kubernetes via K3s, containerd, kubectl |
| AI inference and API serving | Python, scikit-learn, Joblib, FastAPI, Pydantic, Uvicorn |
| Diagnostics and benchmarking | Python diagnostic and benchmark scripts, curl, pytest, CSV and JSON evidence |
| Development and reporting | VS Code Remote SSH, Git, Jupyter, pandas, Matplotlib, Mistune |

## Infrastructure implementation

All deployments expose `GET /health` and `POST /predict`. The network path and responsibility for detecting failures differ by deployment.

| Deployment | Access from the VM | Resource controls | Health and recovery |
| --- | --- | --- | --- |
| Native Linux | Uvicorn on `127.0.0.1:8000` | No explicit CPU cap | Application health endpoint and manual process management |
| Docker | Port 8000 published on VM loopback, with Uvicorn listening on all container interfaces | 1 CPU, 512 MiB limit | Container health check and separate host-side HTTP validation |
| Kubernetes | ClusterIP Service on port 8000 | Requests of 100m CPU and 128 MiB, limits of 1 CPU and 384 MiB | Startup, readiness and liveness probes plus a single-replica Deployment controller |

## Controlled incident investigations

| Incident | Verified cause | Remediation | Recovery evidence |
| --- | --- | --- | --- |
| INC-001 · Configuration access denied | Removing group read permission blocked the service account | Restored file mode `0640` | The account read the file and its readability check exited with status 0 |
| INC-002 · Published port unreachable | Uvicorn listened only on container loopback, so the internal health check still passed | Bound Uvicorn to `0.0.0.0` inside the container and retained host loopback publishing | Health and prediction returned HTTP 200 through the published port |
| INC-003 · Container startup failed | An empty bind-mounted file hid the packaged model and Joblib raised `EOFError` | Recreated the container without the mount | Startup completed and health and prediction returned HTTP 200 |
| INC-004 · Rollout stalled | The readiness probe received HTTP 404 from `/invalid-health` | Reapplied the manifest with `/health` | Rollout completed with one ready replica and a healthy EndpointSlice endpoint |

The [incident reports](docs/incident_reports.md) document the checks, remediation commands and a separate pod replacement experiment.

## Benchmark results

Each deployment received 20 warm-up requests followed by three runs of 300 sequential requests at concurrency one. Warm-ups are excluded. The official Docker figures use the replacement run after a CSV export failure.

| Metric | Native Linux | Docker | Kubernetes |
| --- | ---: | ---: | ---: |
| Measured requests | 900 | 900 | 900 |
| Request failures | 0 | 0 | 0 |
| Prediction agreement (%) | 100 | 100 | 100 |
| Throughput (req/s) | 339.242 | 323.337 | 315.169 |
| Mean latency (ms) | 2.918 | 3.061 | 3.143 |
| p95 latency (ms) | 3.238 | 3.587 | 3.545 |
| p99 latency (ms) | 3.651 | 4.539 | 4.951 |
| Maximum latency (ms) | 82.610 | 5.773 | 119.497 |
| Post-benchmark VM used memory (MiB) | 340 | 395 | 818 |
| Post-benchmark application process RSS (MiB) | 145.03 | 146.20 | 147.65 |

- **Throughput and latency.** Native Linux led on throughput and p99 latency. Docker recorded the lowest maximum latency. More than 98% of each of the slowest native and Kubernetes requests elapsed inside the timed inference interval. The cause of those delays remains unresolved.
- **Memory.** Kubernetes used 2.41 times as much VM memory as native Linux after the benchmark. Application resident set size (RSS) varied by only 2.62 MiB. These snapshots cannot establish peak usage or the cost of individual components.
- **Deployment choice.** Docker provided portable packaging and resource controls. Kubernetes added readiness-aware routing and automated pod replacement. Network paths, limits, logging and test sessions differed, so the measurements cannot isolate runtime overhead.

## Repository structure

```text
app/                       FastAPI service, model wrapper and training code
assets/
├── architecture_diagram.png  Final Canva illustration
└── architecture.svg          Original technical reference and export fallback
docs/
├── benchmark_analysis.md  Performance comparison
├── incident_reports.md    Incident investigations
├── setup.md               Laboratory setup and reproduction
└── technical_report.pdf   Illustrated technical report
infra/kubernetes.yaml      Deployment and Service
results/                   Request records, summaries, diagnostics and memory snapshots
scripts/
├── benchmark.py           Sequential HTTP workload
├── diagnostics.py         System and application checks
└── export_report.py       Offline HTML export
tests/test_api.py          API tests
Dockerfile                 Container build and health check
requirements.txt           Application dependencies
requirements-report.txt    Reporting dependencies
technical_report.ipynb     Executed analysis with seven charts
```

## Getting started

To inspect the results without starting services, open the [executed notebook](technical_report.ipynb). To generate the standalone HTML from its saved outputs, run these commands from the repository root with Python 3.12.

```bash
python3.12 -m venv .report-venv
.report-venv/bin/python -m pip install -r requirements-report.txt
.report-venv/bin/python scripts/export_report.py
```

Open `technical_report.html` locally. The [setup guide](docs/setup.md) covers native installation, model preparation, API tests, container and cluster deployment, diagnostics, benchmark execution, cleanup and report reproduction.

## Documentation and deliverables

| Resource | Contents |
| --- | --- |
| [Technical Report (PDF)](docs/technical_report.pdf) | Architecture, diagnostic investigations, benchmark findings and limitations |
| [Technical report notebook](technical_report.ipynb) | Executable analysis and saved charts |
| [Laboratory setup guide](docs/setup.md) | Environment preparation and reproduction steps |
| [Incident investigation reports](docs/incident_reports.md) | Symptoms, diagnostic evidence, fixes and recovery checks |
| [Benchmark analysis](docs/benchmark_analysis.md) | Methodology, performance comparisons and limitations |
| [Experimental evidence](results/) | Official CSV measurements and sanitized diagnostic JSON |
| [Diagnostic utility](scripts/diagnostics.py) | Automated checks for each deployment mode |
| [Benchmark utility](scripts/benchmark.py) | Workload generation, request timing and result export |

## Limitations and future work

This educational lab used one virtual machine and a sequential synthetic workload. Label agreement measures consistency with synthetic rules. Real-world predictive accuracy, maximum serving capacity and production availability remain untested. The scope excluded GPU administration, physical enterprise servers and multi-node clusters.

Future experiments could vary concurrency, sample resources continuously and control CPU allocation across deployments to investigate tail latency.

## Author

Vishal Srikanth
