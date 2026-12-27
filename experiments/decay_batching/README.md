# Decay batching probe and replay budget

[Local pilot](../local_pilot/README.md) · [Offline calculator](replay-cost.html) · [Stock timings](observed/timing.json) · [Fixed-clock comparison](observed/comparison.json)

This experiment measures the cost of one decay pass. It runs the pinned AutoMem scorer with real, disposable FalkorDB and Qdrant services and synthetic records. There are no model requests, production endpoints or private inputs.

## Reproduce

Use Python 3.12, Git, curl, Docker Compose v2 and a local daemon. Start at the evals repository root. The launcher expects a sibling AutoMem checkout containing [db9150a](https://github.com/verygoodplugins/automem/commit/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb). Set `AUTOMEM_REPO` to its absolute path for other layouts. On Apple Silicon the pinned images may require amd64 support.

```sh
python3.12 -m venv .venv-decay
source .venv-decay/bin/activate
python -m pip install -r experiments/decay_batching/requirements.txt
bash experiments/decay_batching/run.sh compare
bash experiments/decay_batching/run.sh timing
bash experiments/decay_batching/run.sh validate --keepalive
```

The [launcher](run.sh) exports committed source into a fresh trial directory under `TMPDIR` or `/tmp`. It prints the path and starts a random Compose project on ephemeral loopback ports. Cleanup removes only that project's containers and volumes. Each successful trial writes its own `comparison.json` or `timing.json`. Copy the reports somewhere persistent before temporary storage is recycled. The committed `observed/` files remain unchanged.

The [mixed-fixture checks](validate.py) write `validation.json`. Each mode accepts an optional `--keepalive` argument to reuse one HTTP connection to Qdrant on loopback. Keep that setting identical across the arms of a comparison. The default retains the original transport. Inspect the first warning on failure and discard the trial. A successful stock return alone cannot establish that the stores agree.

## Local replication and safety

The [Apple Silicon replication](observed/local-arm64/README.md) measured a **10.3×** speedup on the original synthetic chain. The sparse and dense checks also matched all eligible IDs, scores, vector payloads and rendered search packets on idle stores. In both fixtures a second writer exposed two stale scores even though the stores agreed. Keep grouping restricted to isolated replay with exclusive writes and verified retries.

## Measurements from 27 December 2026

| Eligible records | First stock pass | Second stock pass |
|---:|---:|---:|
| 500 | 3.03 s | 2.40 s |
| 2,500 | 14.14 s | 20.84 s |
| 5,000 | 38.37 s | 32.67 s |

In a separate 2,500-record comparison, stock took 22.19 s. Grouped writes took 2.32, 2.68 and 3.12 s. The ratio of the single stock run to the grouped median was **8.3×** on that fixture. All graph scores agreed exactly. All vector payload scores matched the corresponding graph score within 0.000001. Treat the timings as a starting point for replication. Changing the graph density, platform, indexes, disk or other load can change the result.

When the packaged launcher was [rerun](observed/verification/comparison.json), the 2,500 scores matched on all four passes. Stock took 25.07 s and the grouped median was 2.66 s. The [stock sweep](observed/verification/timing.json) at 5,000 took 49.22 and 47.55 s. Timing varies by run. Validate the scores and compare timings on your hardware before budgeting a longer replay. The calculator retains the original measurements.

The [probe](probe.py) seeds indexed IDs, a chain of n−1 relationships, equal importance above the filter and placeholder 1,024-dimensional vectors. It clears the relationship cache between passes. Timing includes database operations and excludes setup and verification. The original host had a four-CPU quota. Comparison order is grouped, stock, grouped, grouped. Every comparison resets initial scores and freezes the scoring instant. The prototype prefetches relationship counts and buffers updates in groups of 128, including the final partial group. It reuses the scorer and intercepts the pinned graph write query. Run on a quiescent synthetic store only.

The [mixed-fixture checks](observed/local-arm64/README.md#failure-boundaries) exercise skipped and archived records, unlinked nodes, multiple edges, concurrent edits, partial writes and retry recovery. This prototype provides no atomicity across the two stores.

## Use the calculator

Open `experiments/decay_batching/replay-cost.html` in a browser from disk. GitHub displays the source. It needs no web server or external scripts. Start with **Shared model work**, then try **Repeat per policy** and **Replay saved outputs**. Change the measured timings, model rates, edits, available capacity and token prices for your hardware. Preset buttons restore defaults before applying their changes.

The default models three policies and 5,000 records growing linearly from zero over 365 days. It approximates the average eligible count as half the final corpus. It uses the two-run stock mean (17.49 s) and the separate grouped median (2.68 s) per 2,500 records. It predicts 5,000 model calls, about 2.74 million record updates and roughly 4.22 hours of serial model work plus grouped decay. With model outputs already saved, the grouped decay component alone is about 49 minutes. Neither number measures a complete annual simulation.
