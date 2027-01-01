# Can one Qdrant operation update several equal scores?

Grouping equal scores reduced Qdrant payload operations from 728,649 to 296,128 and total time by 37.7% on the custom runner. Both runs verified all scores and rankings. The original disk-backed replay also completed when given more time. It took 23.2 minutes, of which 19.2 minutes went to vector writes.

## Why this test

The fixed annual trial hit its 14-minute alarm during a vector write on December 28. We ran the same annual stage with its original disk-backed storage, loopback connections, CPU limits, [scorer](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/consolidation.py) and [fixture](https://github.com/verygoodplugins/automem-evals/blob/47af3cc38fac9a62c351710bf4b54f634a186908/experiments/local_pilot/clock/trial.py). A temporary copy of the merged profiler used the dispatcher's ports and scratch directory and extended the diagnostic alarm to 55 minutes. The installed timer and its limits stayed unchanged.

At pass 270 the fixed runner had verified 401,407 pairs in 809.2 seconds. The next 30 passes took 168.9 seconds, putting the old deadline inside that interval. Later intervals contain more eligible records.

Older memories eventually reach a minimum score based on importance. Many share that exact value. In a disposable single-writer graph we can send one score and a list of IDs instead of repeating the same payload. For example, two records at 0.15 share one operation. An adjacent floating-point value stays separate.

## Paired experiment

The separate custom runner uses temporary in-memory database storage and different CPU and network settings. Compare the **two custom columns** to estimate the effect of grouping. Differences between runners also include the rest of the environment. No grouped run was performed on the fixed dispatcher.

| Annual stage | Fixed control | Custom control | Custom grouped |
|---|---:|---:|---:|
| Cold preparation | 88.70 | 14.85 | 14.76 |
| Record synchronization | 6.61 | 4.05 | 3.72 |
| Scoring, buffering and grouping | 49.43 | 48.17 | 47.08 |
| Graph score writes | 17.56 | 15.71 | 12.22 |
| Vector score writes | 1,154.16 | 353.47 | 179.28 |
| Daily verification | 30.47 | 30.64 | 29.06 |
| Other work and final checks | 46.22 | 14.36 | 13.58 |
| **Total seconds** | 1,393.13 | 481.25 | 299.70 |

The timer covers cold preparation through final verification. It excludes container startup, teardown and unrelated nightly jobs. The vector timer includes client processing and waiting for Qdrant. Grouping reduced vector-write time by 49.3%. Scoring, buffering and grouping together changed by -1.09 seconds. All three runs kept the same 5,875 synchronous vector requests and 728,649 point updates. Each request covered at most 128 points. Only the grouped worker combined operations within a request.

Each run checked the stored graph and vector values after all 364 decay passes against the same reference. All had 5,155 warm fixture hits, 4,990 surviving source pairs, 103 supported answers, two correct abstentions, the expected ranking digest and successful cleanup. These deterministic probes use synthetic topic vectors and an extractive reader. They measure parity of the replay and say nothing about production answer quality.

## Limits and next decision

One paired run per condition gives a directional estimate. The previous day's ungrouped custom run took 501.37 seconds. The fixture has just five importance values. More varied scores, more frequent edits or fewer old records could shrink the benefit. The experiment assumes one writer. It does not address concurrent updates.

Keep the two-stage schedule and production behavior unchanged. Measure the grouped worker on the fixed storage path before proposing a rollout. The [promotion criteria](../../experiments/local_pilot/lab/HOST.md#trial-the-annual-job) require two complete combined trials below 900 seconds each.

## Reproduction

Follow the [paired run instructions](../../experiments/local_pilot/lab/README.md#comparing-equal-score-updates) and check the [worker](../../experiments/local_pilot/lab/profile_worker.py) and [builder](../../experiments/local_pilot/lab/build_profile.py). Both custom jobs used qdrant-client 1.11.3, falkordb 1.0.9 and the same container runtime. The fixture SHA-256 was `2563f292e5347f085f1026e74899713f2fa3fd81c24942072eb54494975bac0d`.

| Job | Worker SHA-256 |
|---|---|
| Control `5e28c364ba44c366` | `778dcbb2ed7dc930e4039fa3739c104f2f98113b3daeb1c7b17a7a07a5a94720` |
| Grouped `2ab4a413cf446dcb` | `ed51dfcb43d03ac43349c59d3e761ff16e8d6b0204bb94f89fc8498923240fb1` |
