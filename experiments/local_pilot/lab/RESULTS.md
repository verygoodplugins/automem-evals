# Synthetic CPU lab acceptance · 27 December 2026

[Runbook](README.md) · [Host configuration](HOST.md) · [Earlier measurements](../../decay_batching/README.md)

**Use one job at a time for latency measurements.** Three seeded database pairs fit on the existing VM. These tests cover a quiescent synthetic chain with placeholder vectors. They do not measure a year of replay, full API stacks, live inference, production safety or an official benchmark.

## Fixed-clock comparison

| Trial | Grouped 1 | Stock | Grouped 2 | Grouped 3 | Grouped median | Stock / median |
|---|---:|---:|---:|---:|---:|---:|
| Initial | 3.654 s | 14.056 s | 3.535 s | 3.557 s | 3.557 s | 3.95× |
| Restricted operator repeat | 3.543 s | 15.286 s | 3.248 s | 2.687 s | 3.248 s | 4.71× |

Every pass processed 2,500 records. Within each trial the graph scores matched exactly for every ID. Every vector score differed from its graph score by less than 0.000001. Each comparison used its own fixed scoring instant, reset initial scores and cleared the degree cache. The stock run is one observation per trial. The [original probe](../../decay_batching/probe.py) rejects scorer warnings, missing scores and partial results. The earlier reference saw 22.19 s stock and 2.68 s grouped median. Different hardware, load, storage and networking limit comparisons. Grouped writes remain experimental.

## Stock sizing and coexistence

| Records | First pass | Second pass |
|---:|---:|---:|
| 500 | 2.897 s | 3.579 s |
| 2,500 | 15.643 s | 13.945 s |
| 5,000 | 26.875 s | 30.802 s |

One initial sizing launch aborted **before scoring**. RootlessKit tried to bind a recently used client port in TIME_WAIT. After confirming clean teardown, the operator [reserved the first 1,024 ports](HOST.md#rootless-docker) from automatic host allocation and retried the unchanged launcher. All six passes completed without scorer warnings. No partial data counted.

In the separate capacity trial, three Compose projects stayed up concurrently on six distinct IPv4 loopback ports. Each held 5,000 graph nodes, 4,999 edges and 5,000 vector points. All three used the same collection name. After loading and waiting five seconds, counts held and each store returned only its own canary vector ID. A simultaneous benchmark launch was rejected. All trials ended with zero containers, volumes and custom networks.

| Operation | Wall s | CPU s | Mean cores | Peak RAM GiB | Peak disk GiB | Disk rise MiB | Throttled periods / ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Compare | 30.613 | 31.288 | 1.02 | 3.101 | 1.222 | 24.23 | 2 / 65.0 |
| Timing | 101.474 | 144.606 | 1.43 | 3.193 | 1.233 | 34.61 | 2 / 64.5 |
| Capacity | 19.376 | 42.247 | 2.18 | 3.820 | 1.308 | 111.38 | 60 / 1,287.5 |
| Repeat | 30.379 | 32.999 | 1.09 | 3.293 | 1.223 | 24.29 | 1 / 38.3 |

Pass timers cover only decay. Wall times include stack startup, seeding, validation and teardown with images cached. CPU and throttle are deltas from the entire service slice, including Docker. Peak values sample cgroup memory, including page cache, and used workspace filesystem bytes about every 250 ms. They may miss short spikes. There were no memory-high or OOM events. Resource figures cover successful trials.

## Reproduction manifest

- [Evals](https://github.com/verygoodplugins/automem-evals/commit/9bc903e9d468c6aca7e6b1f57f313e806b4d077a) `9bc903e9d468c6aca7e6b1f57f313e806b4d077a` matched the local branch, its remote-tracking ref and GitHub at handoff. The VM independently fetched the exact object. No local pilot edits went to the VM.
- [AutoMem](https://github.com/verygoodplugins/automem/commit/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb) `db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb`. Both checkouts clean, detached and read-only to the service. Inventory tests passed 5/5 on the VM.
- Ubuntu 24.04 LTS, AMD EPYC Milan, KVM, four vCPUs and approximately 15 GiB visible RAM.
- Python 3.12.3, pip 24.0, Git 2.43.0, [resolved Python packages](requirements.lock). Docker CE and rootless extras 29.10.2, Compose plugin 5.8.1, Buildx 0.39.1, containerd 2.4.3, slirp4netns 1.2.1, uidmap 1:4.13+dfsg1-4ubuntu3.4. The installed plugin provides the [Compose v2 CLI behavior](https://docs.docker.com/compose/intro/history/).
- Docker image inspection verified the pinned index digests and linux/amd64. Registry manifest inspection selected the matching platform entries below.

| Image | Index SHA-256 | linux/amd64 manifest SHA-256 |
|---|---|---|
| FalkorDB | `581f33b16b77e4eaf07ad5c862c470d02bd53113b06aad9b8030620e730d8977` | `14ea810bac19deadf2437063e47207cbe504bcc7bfca8d040e24608a72141157` |
| Qdrant | `da426bb8aa0ba0a3032b3110e71d0d1516d51a686aa17b39bde4e090ce3b8e7c` | `ca266e5a5f66aec9f08c559e6f7ace93e91a502738b1b2e4626f41b97fe66140` |

## Local handoff and spend

The local team's v1 fixture lost the reply before acknowledgement, reopened its SQLite ledger, recovered the receipt and applied one acknowledgement. Duplicate applications were zero. A second job hit the cache with one synthetic generation total. All 13 inference tests passed locally. No socket, model call, credentials or cross-host transport was needed for this check.

The trials used existing capacity and no paid inference.
