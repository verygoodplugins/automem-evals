# Local decay replication, 27 December 2026

**Decision** — Keep the grouped path in the isolated lab. Concurrent edits produced stale scores in both stores. A failed batch left a separate, observable consistency gap. There is no production patch or default change.

## Setup

The unmodified [comparison](comparison.json) used evals `9bc903e` and AutoMem `db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb`. The timing rerun and validation use the same exported consolidator and [images](../../compose.yaml), with HTTP connection reuse enabled for Qdrant. Both images resolved to arm64. Docker Desktop Engine 29.10.2 reported 18 CPUs and 105.9 GiB available to its Linux VM. The host ran Python 3.12.13 with [these dependencies](../../requirements.txt), HTTPX 0.29.0 and Redis client 5.3.1. Each trial used a fresh project with random loopback ports and removed its containers and volumes. All fixtures and vectors were synthetic. No external model requests or paid inference were involved.

Use the [setup instructions](../../README.md#reproduce) and then run these commands from the evals checkout.

```sh
bash experiments/decay_batching/run.sh compare
bash experiments/decay_batching/run.sh timing --keepalive
bash experiments/decay_batching/run.sh validate --keepalive
```

## Original chain and sizing sweep

On 2,500 records, stock took 4.684 s and the three grouped passes took 0.455, 0.409 and 0.462 s. The ratio of stock to the grouped median was 10.3×. All graph scores agreed exactly across those passes. Every vector score agreed with the respective graph score within 0.000001. The complete comparison launcher took 16.41 s including image preparation and verification. Its peak resident set reported by macOS `time -lp` was 98.8 MiB, excluding the Docker VM.

The original sizing sweep repeatedly aborted. A diagnostic rerun caught 687 Qdrant sync warnings in a single 2,500-record pass while the product returned success. The client reported HTTP disconnects. Qdrant client 1.11.3 disables keepalive on loopback by default. This sweep makes 16,000 individual payload writes in addition to setup and reads. The host had 16,384 ephemeral ports. Connection churn is a plausible contributor, but these observations do not isolate the cause.

[Stock sizing with one reusable connection](timing.json) completed without warnings and verified every graph and vector score. Launcher time was 103.35 s and peak resident set was 108.7 MiB. The workload shared a busy desktop, and part of the 5,000-record trial overlapped a separate validation project. Treat the variation as a reason to repeat serially in the dedicated CPU lab. These timings do not measure an annual simulation.

| Eligible | First pass | Second pass |
|---:|---:|---:|
| 500 | 0.794 s | 0.796 s |
| 2,500 | 4.115 s | 7.166 s |
| 5,000 | 67.903 s | 19.606 s |

## Eligibility and readback

[Validation](validation.json) used a fixed clock, rate 0.01, minimum importance 0.3 and cold relationship caches. Each fixture contained 389 memories and 389 additional edges to an entity excluded from memory degrees. Fixtures included isolated records, parallel and reverse relationships, records at and below the threshold, missing importance, archived records and expired records. Dry runs and empty selections had to leave scores and payloads unchanged.

Each shuffled sequence ran stock and grouping three times each. The two paths selected exactly 269 IDs including 25 expired records. Expiration changes current retrieval eligibility while this scheduled decay filter checks only archive state and importance. The pinned fetch omits confidence, so the scorer uses its default 0.5. Grouping preserved both behaviors. The stock path made 270 graph reads, 269 graph writes and 269 vector writes. Grouping made two graph reads and three writes per store, in batches of 128, 128 and 13. These counts measure client calls, excluding setup and verification.

| Fixture | Memory edges | Stock median | Grouped median | Ratio |
|---|---:|---:|---:|---:|
| Sparse | 99 | 0.438 s | 0.144 s | 3.05× |
| Dense | 4,658 | 0.459 s | 0.152 s | 3.03× |

Validation took 5.80 s including setup and readback after the databases came up. The Python process peaked at 92.3 MiB resident. These short trials ran serially within the project on a shared desktop. Each grouped pass still buffers the entire selection in memory.

A [fresh repeat](validation-repeat.json) after the annual trial took 25.74 s. Sparse stock and grouped medians were 1.843 and 0.302 s, a 6.10× ratio. Dense medians were 2.045 and 0.312 s, a 6.55× ratio. The same eligibility, retrieval, partial failure, retry and stale-write checks passed. The wide timing variation limits how well either run predicts performance on another host.

Every graph score, vector payload and top-five packet matched across passes. [The probe](../../validate.py) used three exact Qdrant searches with 48 candidates, omitted archived and expired records and applied AutoMem's metadata scorer at relevance weights 0 and 0.20. It compared JSON of score, ID and content, rounding final ranking scores to seven decimals. Full HTTP recall, MCP formatting, ties in other datasets and concurrent client latency remain separate checks.

## Failure boundaries

* After the second graph batch, an injected disconnect allowed only seven corresponding vector updates to commit. That left 121 different scores. Recomputing the entire pass at the same instant without other writers restored all scores, payloads and retrieval packets. The unstarted final 13 updates also completed. Reusing the original buffered writes after an edit is unsafe.
* A second thread archived one memory and raised another's importance between scoring and flush. Both graph and vector scores agreed, yet two scores differed from freshly scoring the edited state. The archive had received an ineligible update. Cross-store equality cannot catch this failure.
* For product work, require version checks on score inputs and eligibility at commit time, including access and relationship changes. Record pending vector updates durably with their graph revision, reject superseded retries and verify readback. Test deletes, missing vector points, process crashes and reader concurrency before any rollout. Preserve the stock path as the reference.
