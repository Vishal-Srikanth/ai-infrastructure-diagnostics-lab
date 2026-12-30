# Comparative Deployment Performance

## Objective

Compare the observed performance and resource consumption
of the same AI inference application deployed natively,
through Docker, and through single-node K3s.

## Methodology

- Isolated ARM64 Ubuntu virtual machine.
- Two virtual CPUs and approximately 2 GiB RAM.
- Random Forest inference model, version 1.0.0.
- Twenty warm-up requests per environment.
- Three runs of 300 sequential requests per environment.
- Balanced healthy, degraded, and critical inputs.
- Five-second request timeout.
- Concurrency of one.
- 2,700 official measured requests in total.

BENCH-DOCKER-002 is the official Docker experiment.
BENCH-DOCKER-001 was excluded following a confirmed
evidence serialization failure.

## Aggregate Performance

| Metric | Native | Docker | Kubernetes |
|---|---:|---:|---:|
| Requests | 900 | 900 | 900 |
| Successful | 900 | 900 | 900 |
| Prediction agreement (%) | 100 | 100 | 100 |
| Error rate (%) | 0 | 0 | 0 |
| Throughput (req/s) | 339.242 | 323.337 | 315.169 |
| Mean latency (ms) | 2.918 | 3.061 | 3.143 |
| p50 latency (ms) | 2.763 | 2.975 | 2.902 |
| p95 latency (ms) | 3.238 | 3.587 | 3.545 |
| p99 latency (ms) | 3.651 | 4.539 | 4.951 |
| Maximum latency (ms) | 82.610 | 5.773 | 119.497 |
| Latency standard deviation (ms) | 2.665 | 0.312 | 3.901 |
| Mean inference (ms) | 2.401 | 2.437 | 2.590 |
| p95 inference (ms) | 2.618 | 2.845 | 2.856 |

## Resource Consumption

| Metric | Native | Docker | Kubernetes |
|---|---:|---:|---:|
| Pre-benchmark VM used memory (MiB) | 339 | 404 | 829 |
| Post-benchmark VM used memory (MiB) | 340 | 395 | 818 |
| Post-benchmark available memory (MiB) | 1618 | 1564 | 1140 |
| Post-benchmark swap usage (MiB) | 0 | 0 | 18 |
| Post-benchmark application RSS (MiB) | 145.03 | 146.20 | 147.65 |

## Findings

### Performance

Native deployment achieved the highest observed throughput
and lowest aggregate mean and percentile latencies.

Relative to native deployment, observed throughput was
approximately 4.69% lower for Docker and 7.10% lower
for Kubernetes.

Docker exhibited the lowest observed maximum latency
and latency standard deviation.

These results describe the tested configurations rather
than isolated runtime overhead or maximum serving capacity.

### Memory Consumption

Kubernetes post-benchmark VM memory consumption was
approximately 2.41 times that of native deployment.

Application process RSS remained within approximately
145 to 148 MiB across the three environments.

This suggests that supporting infrastructure contributes
substantially to the observed system memory differences.

Individual infrastructure component costs were not isolated.

### Tail Latency

Kubernetes and native deployment exhibited isolated
latency outliers of 119.497 ms and 82.610 ms respectively.

Both requests completed successfully.

More than 98% of each request's latency occurred within
the timed inference operation.

The underlying causes remain undetermined.

All original measurements were retained.

## Deployment Trade-offs

Native deployment offers simplicity and low observed
resource consumption but requires direct environment
and application lifecycle management.

Docker provides portable packaging, dependency isolation,
resource controls, and container lifecycle management.

Kubernetes provides declarative deployment management,
health probes, service abstraction, and automated pod
replacement, with additional infrastructure complexity.

Deployment selection should account for operational
requirements rather than inference performance alone.

## Experimental Limitations

- Single ARM64 VM and single-node Kubernetes cluster.
- Sequential requests rather than concurrent load testing.
- Different network paths across deployment environments.
- Different CPU and memory constraints.
- Different Python patch versions.
- Native foreground logging versus container runtime logging.
- Sequential experiments conducted at different times.
- No continuous resource profiling or host contention tracking.
- Resource snapshots do not represent peak consumption.
- Process RSS and container memory accounting are distinct.
- No statistically controlled causal overhead measurement.
- No production availability or scalability claims.
- Synthetic expected-label agreement does not establish
  real-world predictive accuracy.

## Conclusion

All three deployment configurations successfully served
the standardized inference workload.

Native deployment achieved the best observed aggregate
performance, while Docker and Kubernetes provided additional
deployment and operational capabilities.

System memory consumption was the largest observed
resource differentiator.

The experiments demonstrate practical deployment,
diagnostic, troubleshooting, and performance evaluation
skills within the defined laboratory scope.
