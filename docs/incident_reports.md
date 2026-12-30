
# Infrastructure Incident Investigation Reports

## Overview

This document records controlled infrastructure failure experiments
conducted as part of the AI Infrastructure & Diagnostics Lab.

The objective was to develop practical troubleshooting capabilities
across Linux administration, container networking, application
startup, and Kubernetes workload orchestration.

All controlled incidents were introduced in an isolated laboratory
environment and investigated using evidence-driven diagnostic methods.

## Laboratory Environment

| Component | Configuration |
|---|---|
| Host architecture | Apple M2, ARM64 |
| Virtualization | UTM, Apple Virtualization |
| Guest operating system | Ubuntu Server 24.04.5 LTS |
| Linux kernel | 6.8.0-163-generic |
| Virtual CPUs | 2 |
| Allocated memory | 2 GiB |
| Virtual storage | 30 GiB |
| Docker Engine | 29.10.2 |
| Kubernetes distribution | K3s v1.37.4+k3s1 |
| Application | FastAPI inference service |
| Model version | 1.0.0 |

## Incident Summary

| ID | Infrastructure Layer | Failure | Status |
|---|---|---|---|
| INC-001 | Linux administration | Configuration access denied | Resolved |
| INC-002 | Container networking | Published endpoint unreachable | Resolved |
| INC-003 | Application and container storage | Inference service startup failure | Resolved |
| INC-004 | Kubernetes orchestration | Readiness probe failure | Resolved |

## Investigation Methodology

Each controlled investigation followed a consistent workflow:

1. Establish a healthy operational baseline.
2. Introduce one controlled configuration fault.
3. Observe and reproduce the failure.
4. Form hypotheses across relevant infrastructure layers.
5. Collect diagnostic evidence.
6. Identify the root cause.
7. Apply targeted remediation.
8. Verify recovery and document preventive measures.

---

## INC-001: Linux Configuration Access Failure

### Classification

- Layer: Operating system and access control
- Environment: Ubuntu Server virtual machine
- Affected component: Application configuration file
- Status: Resolved

### Healthy Baseline

A dedicated non-login service account, aiapp, was created to
represent an application execution identity.

The application directory was owned by labadmin:aiapp with
permission mode 750.

The configuration file was owned by labadmin:aiapp with
permission mode 640.

The service account successfully read the configuration file:

    sudo -u aiapp cat /opt/ai-infra-lab/app.conf

Observed output:

    APP_ENV=development

### Fault Reproduction

Group read access was intentionally removed:

    chmod 600 /opt/ai-infra-lab/app.conf

The same read operation was repeated under the service identity.

Observed error:

    Permission denied

### Investigation

Potential causes included incorrect file ownership, insufficient
directory traversal permissions, incorrect group membership,
and restrictive file permissions.

Diagnostic commands:

    id aiapp
    ls -ld /opt/ai-infra-lab
    stat /opt/ai-infra-lab/app.conf
    namei -l /opt/ai-infra-lab/app.conf
    sudo -u aiapp test -r /opt/ai-infra-lab/app.conf
    echo $?

The readability test returned exit code 1.

Directory traversal permissions and group ownership were
consistent with the intended configuration.

The configuration file had permission mode 600, preventing
the service account from reading it through group membership.

### Root Cause

The configuration file's group read permission was removed.
The service account was not the file owner and therefore
could not access the file.

### Remediation

Restore the intended least-privilege permission configuration:

    chmod 640 /opt/ai-infra-lab/app.conf

### Recovery Verification

    sudo -u aiapp cat /opt/ai-infra-lab/app.conf
    sudo -u aiapp test -r /opt/ai-infra-lab/app.conf
    echo $?

Observed results:

- Configuration content successfully retrieved.
- File permissions restored to 640.
- Readability test returned exit code 0.

### Prevention

- Validate permissions using the actual service identity.
- Preserve least-privilege ownership and access controls.
- Include configuration readability in deployment validation.
- Avoid unnecessarily broad permissions as a troubleshooting fix.

### Limitations

This experiment demonstrated a configuration access failure.
It did not represent an outage of a running production application.

---

## INC-002: Container Connectivity Failure

### Classification

- Layer: Container networking and application binding
- Environment: Docker Engine
- Affected component: Published inference service endpoint
- Status: Resolved

### Healthy Baseline

The inference service was running in a Docker container with:

- Application binding: 0.0.0.0:8000
- Host port binding: Loopback interface
- Container health: Healthy
- Application health endpoint: HTTP 200

### Fault Reproduction

A separate incident container was launched using the same
application image but with Uvicorn bound to 127.0.0.1 inside
the container.

    sudo docker run -d \
      --name incident-002 \
      --memory=384m \
      --cpus=1 \
      -p 127.0.0.1:8001:8000 \
      ai-infra-lab:1.0.0 \
      python -m uvicorn app.main:app \
      --host 127.0.0.1 --port 8000

The container reported a healthy state, but requests to its
published endpoint failed.

Observed symptom:

    curl: (56) Recv failure: Connection reset by peer

### Investigation

Potential causes included application startup failure, incorrect
port mapping, container network isolation, resource exhaustion,
and incorrect application binding.

Diagnostic commands:

    sudo docker ps
    sudo docker logs incident-002
    sudo docker inspect incident-002
    sudo docker stats --no-stream incident-002
    sudo docker exec incident-002 cat /proc/net/tcp

An HTTP request executed inside the incident container returned
a healthy application response.

Requests through the published port and container bridge
address failed.

Socket inspection identified the following distinction:

| Environment | Socket representation |
|---|---|
| Faulty container | 0100007F:1F40 |
| Healthy container | 00000000:1F40 |

The first representation corresponds to 127.0.0.1:8000.
The second corresponds to 0.0.0.0:8000.

The container was running and healthy, with no recorded
OOM termination or container restarts.

### Root Cause

The application was listening exclusively on the loopback
interface inside its container network namespace.

The internal health check could reach the application, but
traffic forwarded to the container's network interface could not.

Container health alone was therefore insufficient to establish
external application accessibility.

### Remediation

The faulty container was removed and recreated using:

    --host 0.0.0.0 --port 8000

The host-side published port remained restricted to loopback.

### Recovery Verification

- Published health endpoint returned HTTP 200.
- Prediction endpoint returned HTTP 200.
- Degraded telemetry was correctly classified.
- Socket binding changed to 00000000:1F40.
- Container remained healthy.
- No OOM termination or restarts were recorded.
- Original baseline service remained accessible during checks.

Recovered prediction:

| Property | Value |
|---|---|
| Prediction | degraded |
| Confidence | 0.9581456420147747 |
| Model version | 1.0.0 |
| Reported inference duration | 23.923 ms |

### Prevention

- Validate application binding inside container namespaces.
- Test published endpoints from outside the container.
- Distinguish internal health checks from client accessibility.
- Include network-level smoke tests in deployment validation.

### Limitations

The experiment used a single-host Docker environment.
Continuous service availability and exact recovery duration
were not measured.

---

## INC-003: Inference Container Startup Failure

### Classification

- Layer: Application startup and container storage
- Environment: Docker Engine
- Affected component: Serialized inference model
- Status: Resolved

### Healthy Baseline

The application image contained a valid serialized model artifact:

    /app/app/model.joblib

The artifact was approximately 313 KiB and contained the
trained model, feature definitions, and model version.

The baseline inference container was healthy.

### Fault Reproduction

An empty temporary model file was created and bind-mounted
over the valid model artifact in a separate incident container.

    FAULT_DIR=$(mktemp -d /tmp/ai-infra-inc003.XXXXXX)
    chmod 755 "$FAULT_DIR"
    touch "$FAULT_DIR/model.joblib"
    chmod 644 "$FAULT_DIR/model.joblib"

    sudo docker run -d \
      --name incident-003 \
      --memory=384m \
      --cpus=1 \
      -p 127.0.0.1:8001:8000 \
      --mount "type=bind,source=$FAULT_DIR/model.joblib,target=/app/app/model.joblib,readonly" \
      ai-infra-lab:1.0.0

Observed symptoms:

- Container exited shortly after creation.
- Container exit code: 3.
- Application endpoint was unreachable.
- Application startup failed.

### Investigation

Potential causes included missing dependencies, insufficient
memory, file permission errors, invalid model serialization,
and incorrect volume configuration.

Diagnostic commands:

    sudo docker ps -a
    sudo docker logs incident-003
    sudo docker inspect incident-003
    stat "$FAULT_DIR/model.joblib"

Application logs identified the following failure sequence:

    FastAPI lifespan startup
        -> HealthModel.load()
        -> joblib.load(MODEL_PATH)
        -> EOFError
        -> Application startup failed

Container inspection confirmed:

| Property | Observed value |
|---|---|
| Container state | Exited |
| Exit code | 3 |
| OOMKilled | false |
| Restart count | 0 |
| Mount type | bind |
| Mount access | Read-only |
| Mounted artifact size | 0 bytes |

The original container retained its valid model artifact
and continued returning HTTP 200 during verification.

### Root Cause

The bind mount obscured the valid model artifact packaged
inside the container image.

The replacement artifact was empty, causing Joblib
deserialization to raise EOFError during application startup.

The application failed before it could begin serving requests.

### Remediation

The failed incident container was removed and recreated
without the faulty bind mount.

The original model artifact packaged inside the image
became accessible again.

### Recovery Verification

- Container returned to a running and healthy state.
- Valid model artifact restored to approximately 313 KiB.
- Application startup completed successfully.
- Health endpoint returned HTTP 200.
- Prediction endpoint returned HTTP 200.
- No OOM termination or restarts were recorded.

Recovered prediction:

| Property | Value |
|---|---|
| Prediction | critical |
| Confidence | 1.0 |
| Model version | 1.0.0 |
| Reported inference duration | 26.940 ms |

The temporary fault artifact and incident container were
removed after validation.

### Prevention

- Validate artifact integrity before deployment.
- Verify bind mount sources and destinations.
- Restrict model artifacts to trusted sources.
- Preserve immutable application image contents.
- Fail explicitly when required model artifacts cannot load.
- Inspect startup logs before assuming a resource failure.

### Limitations

The failure was caused by a deliberately empty replacement
artifact, not physical disk corruption or storage hardware failure.

---

## INC-004: Kubernetes Readiness Probe Failure

### Classification

- Layer: Kubernetes workload orchestration
- Environment: Single-node K3s cluster
- Affected component: Deployment readiness configuration
- Status: Resolved

### Healthy Baseline

The inference application was deployed using a Kubernetes
Deployment and ClusterIP Service.

The Deployment maintained one desired replica with:

- Startup probe: /health
- Readiness probe: /health
- Liveness probe: /health
- Container memory limit: 384 MiB
- Container CPU limit: 1 CPU
- Non-root execution identity

The application and Kubernetes Service returned HTTP 200.

### Fault Reproduction

The live Deployment readiness probe was intentionally changed
to an invalid endpoint without modifying the version-controlled
manifest.

    sudo k3s kubectl patch deployment ai-inference \
      --type=json \
      -p='[{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/invalid-health"}]'

Kubernetes created a new ReplicaSet and a new pod.

The new pod entered the Running phase but did not become Ready.

The previous healthy replica remained available.

Observed rollout failure:

    error: timed out waiting for the condition

### Investigation

Potential causes included application startup failure, resource
pressure, image configuration errors, network failure, and
incorrect health probe configuration.

Diagnostic commands:

    sudo k3s kubectl get deployment,rs,pods -o wide
    sudo k3s kubectl describe pod <faulty-pod>
    sudo k3s kubectl logs <faulty-pod>
    sudo k3s kubectl get endpointslices \
      -l kubernetes.io/service-name=ai-inference -o yaml
    sudo k3s kubectl rollout status deployment/ai-inference \
      --timeout=20s

Observed warning:

    Readiness probe failed: HTTP probe failed with statuscode: 404

The faulty pod returned HTTP 200 from /health and HTTP 404
from /invalid-health.

| Diagnostic property | Observed result |
|---|---|
| Pod phase | Running |
| Pod readiness | False |
| Container restarts | 0 |
| Startup probe | /health |
| Liveness probe | /health |
| Readiness probe | /invalid-health |
| OOM events | 0 |
| Original replica readiness | True |

EndpointSlice inspection showed that the faulty pod was not
ready to receive normal Service traffic.

The original healthy replica remained a ready endpoint.

### Root Cause

The Deployment readiness probe referenced an endpoint that
did not exist in the application.

The application itself was operational, but Kubernetes
correctly withheld readiness because the configured probe
returned HTTP 404.

The rolling update could not complete.

### Remediation

Restore the validated, version-controlled Deployment manifest:

    sudo k3s kubectl apply -f infra/kubernetes.yaml

    sudo k3s kubectl rollout status deployment/ai-inference \
      --timeout=120s

### Recovery Verification

- Deployment rollout completed successfully.
- Desired replicas: 1.
- Ready replicas: 1.
- Available replicas: 1.
- Updated replicas: 1.
- Faulty ReplicaSet scaled to zero replicas.
- Readiness probe restored to /health.
- EndpointSlice contained the healthy application endpoint.
- Application health endpoint returned HTTP 200.
- Prediction endpoint returned HTTP 200.
- Git working tree remained clean.

Recovered prediction:

| Property | Value |
|---|---|
| Prediction | critical |
| Confidence | 1.0 |
| Model version | 1.0.0 |
| Reported inference duration | 17.241 ms |

### Historical Evidence

The automated diagnostic utility subsequently retrieved
the following historical warning information:

| Property | Value |
|---|---|
| Event reason | Unhealthy |
| Warning occurrences | 25 |
| Last recorded occurrence | 2026-12-29T11:59:35Z |
| Current workload state | Healthy |
| Diagnostic classification | WARN |

This demonstrated the distinction between historical incident
evidence and current workload failure.

### Prevention

- Validate health endpoints before configuring probes.
- Keep deployment manifests under version control.
- Inspect individual pod readiness during rolling updates.
- Verify EndpointSlice readiness conditions.
- Monitor rollout completion rather than aggregate replica
  counts alone.
- Preserve historical warning evidence for investigation.

### Limitations

The cluster contained one physical VM node and one desired
application replica.

The original replica remained accessible during sampled
health checks, but uninterrupted availability was not measured.

The experiment does not establish production high availability.

---

## Kubernetes Self-Healing Experiment

A healthy inference pod was deliberately deleted to evaluate
Kubernetes workload reconciliation.

Observed results:

- Deployment controller maintained the desired replica count.
- A replacement pod was created automatically.
- Replacement pod reached Running and Ready.
- Service identity remained unchanged.
- EndpointSlice updated to reference the replacement pod.
- Health and prediction endpoints returned HTTP 200.

This demonstrated automatic workload reconciliation and
Service endpoint updates.

Exact recovery duration and service downtime were not measured.

---

## Additional Infrastructure Observations

These observations were encountered during normal laboratory
operation. They are not counted as controlled incidents.

### OBS-001: Missing PAM Module

Authentication logs reported an inability to load pam_lastlog.so.

Investigation identified an optional PAM configuration entry
referencing a shared library that was not found in the
inspected library directories.

Login remained functional.

No authentication configuration was modified because the
underlying packaging or configuration cause was not established.

### OBS-002: Docker Initialization Warnings

Docker initialization logs reported unsuccessful attempts
to delete nonexistent nftables bridge tables.

The Docker daemon subsequently initialized successfully,
and container execution was validated.

An additional fsverity operation-not-supported warning
was observed.

No firewall or filesystem configuration changes were made.
The underlying warning causes were not fully investigated.

### OBS-003: Container Exit Code 137

A disposable container running a sleep process exited with
code 137 following an explicit Docker stop operation.

This is consistent with SIGKILL termination, potentially
following expiration of the graceful shutdown period.

The exact termination mechanism was not established.
Exit code 137 alone was not treated as proof of an OOM event.

### OBS-004: Elevated Short-Term System Load

The automated diagnostic utility detected elevated normalized
one-minute system load.

| Metric | Initial | Follow-up |
|---|---|---|
| Normalized load | 1.051 | 0.032 |
| Available memory | 56.66% | 57.15% |
| Swap utilization | 0.91% | 0.91% |
| Diagnostic classification | WARN | PASS |

The warning cleared without intervention.

The evidence was consistent with transient workload activity,
but the responsible process was not established.

---

## Simulated Hardware Investigation

### HW-002: ECC Memory Error Investigation

This was a conceptual troubleshooting case study rather than
an actual hardware failure experiment.

A hypothetical enterprise server reporting ECC memory errors
would require investigation across hardware, firmware, kernel,
and workload layers.

Potential evidence sources include:

- Kernel logs and hardware error messages.
- EDAC subsystem counters.
- Corrected and uncorrected memory error records.
- Supported platform hardware management interfaces.
- Firmware and hardware inventory.
- Workload failures correlated with error timestamps.

Example Linux investigation commands:

    sudo journalctl -k
    sudo dmesg -T
    ls /sys/devices/system/edac/mc/

The investigation would distinguish isolated corrected errors
from recurring or uncorrected errors requiring escalation.

Physical component replacement and firmware remediation would
follow platform-specific procedures and authorized maintenance
processes.

No ECC failure was injected or observed in the laboratory VM.

---

## Automated Diagnostic Validation

The infrastructure diagnostic utility was implemented in:

    scripts/diagnostics.py

Sanitized Kubernetes diagnostic evidence is available in:

    results/kubernetes_diagnostics.json

The utility supports:

- Linux environment and resource inspection.
- Network interface, routing, and socket inspection.
- HTTP connectivity and model readiness validation.
- Docker service and container state inspection.
- Kubernetes node, deployment, and pod inspection.
- Historical Kubernetes warning collection.
- Structured JSON reporting.
- Diagnostic summary and exit code generation.

The validated Kubernetes baseline contained:

| Classification | Count |
|---|---|
| PASS | 15 |
| WARN | 1 |
| FAIL | 0 |
| SKIP | 1 |
| Total | 17 |

The warning corresponded to historical readiness failure
evidence from INC-004.

Negative endpoint tests successfully produced HTTP failure
and connection failure classifications with exit code 2.

---

## Cross-Incident Lessons

| Lesson | Supporting Investigation |
|---|---|
| Validate access using the actual service identity | INC-001 |
| Internal health does not guarantee client accessibility | INC-002 |
| Inspect storage mounts and artifact integrity | INC-003 |
| Running and Ready are distinct workload states | INC-004 |
| Resource failures require supporting evidence | INC-003, INC-004, OBS-003 |
| Historical warnings do not necessarily indicate active failure | INC-004 |
| Version-controlled configuration supports reproducible recovery | INC-004 |

## Overall Conclusions

Four controlled infrastructure incidents were reproduced,
investigated, remediated, and verified.

The investigations demonstrated practical troubleshooting
across operating system access control, container networking,
application startup, storage configuration, and Kubernetes
workload orchestration.

The automated diagnostic utility consolidated infrastructure
evidence into a repeatable investigation workflow.

## Scope and Limitations

This project was conducted in an isolated ARM64 virtual
machine using a single-node Kubernetes cluster.

It does not establish experience operating production
infrastructure, physical enterprise servers, multi-node
distributed clusters, or GPU accelerator fleets.

Physical hardware investigations were conceptual case studies.

Customer impact, formal incident resolution times, continuous
availability, and production service-level objectives were
not measured.

All reported findings are limited to the laboratory
configuration and observed experimental evidence.

---

## Final Experimental Evidence Addendum

### OBS-005: Kubernetes Inference Latency Outlier

During BENCH-K8S-001, Run 3, Request 199 recorded
an end-to-end latency of 119.497 ms.

The timed inference operation accounted for 118.666 ms,
or approximately 99.30% of the request latency.

The request completed successfully with the expected
prediction.

No corresponding kernel warnings were found during
the inspected time window.

The underlying cause remains undetermined. The inference
timer measures elapsed wall-clock duration rather than
isolated CPU execution time.

The original measurement was retained.

### OBS-006: Benchmark Evidence Export Failure

BENCH-DOCKER-001 completed all 900 measured requests
successfully but failed during CSV serialization.

Root cause:

The lineterminator argument was incorrectly passed
to list() instead of csv.DictWriter().

The resulting TypeError interrupted evidence export.
The request CSV was empty and the summary CSV was absent.

Remediation:

- Corrected the CSV writer argument placement.
- Preserved the failed export outside the repository.
- Verified CSV serialization using a functional test.
- Verified exclusive file creation behavior.
- Executed an 18-request end-to-end smoke benchmark.
- Confirmed existing Kubernetes evidence integrity.

The correction was committed as e291266.

BENCH-DOCKER-002 was executed as the official replacement
experiment and produced complete, validated evidence.

The original experiment was excluded because of the
instrumentation failure, not its measured performance.

### OBS-007: Native Inference Latency Outlier

During BENCH-NATIVE-001, Run 3, Request 92 recorded
an end-to-end latency of 82.610 ms.

The timed inference operation accounted for 81.690 ms,
or approximately 98.89% of the request latency.

The request successfully returned the expected
degraded classification.

Docker and Kubernetes services were inactive during
the native experiment.

This demonstrates that similar latency spikes can occur
without active containerization or orchestration.

A shared underlying cause between OBS-005 and OBS-007
has not been established.

Both original measurements were retained.

### OBS-008: Runtime Lifecycle and Residual Workloads

Stopping the K3s systemd service did not immediately
terminate all associated container workloads.

Residual runtime processes and application workloads
were identified through process inspection.

The K3s killall utility was used to clean up runtime
processes and networking while preserving cluster data.

A subsequent fresh-boot baseline confirmed the absence
of active runtime services and residual workloads.

Operational lessons:

- Service inactivity does not guarantee workload termination.
- Verify processes and listening sockets after runtime shutdown.
- Distinguish runtime cleanup from cluster uninstallation.
- Disable unnecessary automatic service startup in constrained
  experimental environments.

### Final Automated Diagnostic Validation

| Environment | PASS | WARN | FAIL | SKIP | Overall |
|---|---:|---:|---:|---:|---|
| Native | 10 | 0 | 0 | 2 | PASS |
| Docker | 14 | 0 | 0 | 1 | PASS |
| Kubernetes | 15 | 1 | 0 | 1 | WARN |

The Kubernetes warning reflected historical readiness
failure evidence associated with INC-004.

Skipped checks were intentional and environment-specific.

Sanitized diagnostic evidence is available in results/.
The Docker report is a partial evidence summary rather
than a complete individual-check export.

### Final Benchmark Evidence

All three deployment environments completed 900 official
measured requests each.

Consolidated validation confirmed 2,700 successful requests
and 100% agreement with the expected synthetic labels.

All six request and summary CSV checksums matched their
previously recorded values.

Resource snapshots were consolidated into:

    results/resource_snapshots.csv

Following experimental completion, all runtime services
were inactive, no residual workload processes were detected,
and port 8000 was available.

Final VM used memory was 238 MiB with zero swap usage.
