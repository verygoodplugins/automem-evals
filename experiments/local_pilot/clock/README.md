# Historical clock controls

Run these offline from the evals checkout with Python 3.12. The second command reads the pinned commit from a local sibling Git repository. It exports six files into a temporary directory, disables dotenv and runs a subprocess with an empty environment and no site packages.

```sh
python3.12 -B -m unittest discover -s experiments/local_pilot -p 'test_clock*.py'
python3.12 -B experiments/local_pilot/clock/check_stock.py ../automem
python3.12 -B - <<'PY'
from experiments.local_pilot.clock import run_trial, verify_parity
print(verify_parity())
for days, memories in [(30, 500), (365, 5000)]:
    for rate in (0.005, 0.01, 0.02):
        print(run_trial(days=days, memories=memories, rate=rate))
PY
```

These commands measure a deterministic **in-memory control**. They exercise no external store, model, tokenizer or network. Use [the integrated campaign](../campaign.py) for cached work, reader evaluation and an optional database comparison. The clock timings alone cannot establish the two-hour target.

## Time and events

`Clock(start, events, settings=Settings(), seed=42)` sorts a copy of the input. Supply a list of `Event(**row)` values. Event v1 has an offset-aware ISO `available_at`, integer `sequence`, `kind`, object `payload` and optional original `timestamp`. The latter retains its original UTC offset and must be at or before availability. Use `t_valid` for future validity. The pair of availability instant and sequence must be unique. At the same instant, events execute in sequence before the scheduler poll. Replay a previous point by starting from the original immutable event stream or an earlier checkpoint.

| Kind | Payload and behavior |
| --- | --- |
| `create` | `id`, `content`, optional `importance`, `type`, `archived`, `t_valid`, `t_invalid`. Original creation time initializes access freshness when no access event is available. |
| `edit` | Existing `id` and changed fields. Content revisions change the vector and request fresh worker output when configured. |
| `access` | Existing `id`. Move last access forward from a recorded event. Probes never reinforce. |
| `invalidate` | Existing `id`. Set `t_invalid` from the event timestamp or availability. Current queries exclude the record from that instant, history can still return it. Backdated changes first enter the graph at availability. |
| `link`, `unlink` | `source`, `target`, `relation`. Both nodes must exist. One directed edge per key. |
| `delete` | `id`. Remove the node, its vector and incident edges from the replay state. The original source stream remains unchanged. |
| `probe` | `query`, optional `limit`, `state_mode`, `time_query`. UTC relative windows support today, yesterday, last 24 or 48 hours and last N days. `labels` are scoring-only. |
| `settings` | Changes to job intervals in seconds, `rate`, `threshold`, `weight` and `enrichment`. Tick frequency is fixed for the session. Identity and forgetting are disabled and fail closed if requested. |

`advance(until)` uses an inclusive UTC horizon. It jumps to available events and due polls. Expiration is a validity predicate, so no wall-time timer or destructive sweep is needed. The simulated clock controls date filters, access recency, scoring, validity, worker hour buckets and job eligibility. A callback can take real time without advancing the simulation. Job duration is zero in simulated time. Idle polls do not trigger work. An existing control node can be modeled with `last_run={job: iso_time}`.

On a fresh graph the first poll at startup + 60 seconds fills missing job cursors. This follows `load_control_record` in [the pinned runtime](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/automem/consolidation/runtime_helpers.py). The first daily pass is due at startup + 86,460 seconds. Scheduler order is decay, creative associations, then clustering.

| Closed horizon from startup | Daily decay | Weekly creative | 30-day cluster |
| --- | ---: | ---: | ---: |
| 30 days | 29 | 4 | 0 |
| 30 days + 60 seconds, parity control | 30 | 4 | 1 |
| 365 days | 364 | 52 | 12 |

## Restart and integration

`verify_parity()` compares a minute-stepped reference, a jumping clock and a JSON checkpoint round trip after 15 days + 13 seconds. The 500-source fixture crosses midnight with a revision, a late arrival, a relative lookup and an expired briefing. The test compares the full checkpoint digest including graph and vector snapshots, evidence, remaining events, scheduler cursors, RNG state and worker receipts. Poll counts and measured timings intentionally stay outside the digest. The parity worker returns deterministic receipt stubs.

```python
checkpoint = engine.checkpoint()
restored = Clock.resume(checkpoint, worker=worker, on_probe=observer, after_job=observer_db)
restored.advance(end)
```

Use the same adapters on resume. **Keep source streams, checkpoint JSON, receipts and evidence outside Git.** Checkpoints include pending input and current data. Preserve original evidence and prior versions in the source log. A checkpoint does not restore external databases or a worker ledger. Restore those separately before resuming a connected run.

* `worker(request)` is synchronous on create and content edit. Its adapter validates the model request digest and output, then returns a receipt with `job_id`, `request_digest`, `result_ref` and complete status. Failure stops before committing the event or running later work. The synthetic extraction measures work without injecting model text into the graph.
* `on_probe(now_iso, request, hits)` receives detached data. Give a downstream reader only the query and frozen evidence. Keep scoring labels out of the reader. The callback runs after retrieval.
* `after_job(engine, name)` is an observation hook for store verification. Treat engine state as read-only. On external failure abort the trial and restore a matching checkpoint before retrying.
* The `worker` timing is nested in `create` and `edit`. The `probe` timing includes the observer. Use wall time for the total.

## What the controls establish

The pinned scheduler and decay scorer agree on 35 jobs and 6,420 scores per rate during the 30-day parity run. The independent stock cross-check simulates the control node and supplies graph degrees from the clock. It verifies the configured defaults and ordered due times. It does not exercise database queries. Scheduled decay includes expired records with importance at least 0.3 and excludes archived records. The pinned decay read omits confidence, giving the scorer its 0.5 fallback.

The year fixture has 5,000 source creations, 50 edits, 500 links, 100 scripted accesses, 50 invalidations, 10 deletions and 105 probes. At the default settings each rate generates 728,649 score updates, including 45,892 on expired records. With seed 42 the summary counts for rates 0.005, 0.01 and 0.02 are 604, 378 and 263. Respectively 182, 141 and 97 summary memberships refer to noncurrent items. A single record can contribute multiple memberships. Inspect expired-source contamination separately before changing consolidation eligibility.

The first word of each fictional record is its one-hot topic coordinate. Cosine is one within a topic and zero between topics, so grouping gives the connected components at threshold 0.75. Creative pairing uses a deterministic sample of up to 30 eligible nodes. Component order, type ties and synthetic IDs are stable. Summary nodes are graph-only. The model omits relation confidence, real semantic geometry, background repair, JIT work, full HTTP candidate mixing, graph traversal and client rendering. Its probes are deliberately simple same-topic vector controls. A two-record test shows a ranking reversal at relevance weight 0.2 while weight zero keeps both query scores fixed. Neither the fixture nor the scripted access pattern supports a production recommendation about rate.
