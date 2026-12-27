# Replay observed lifecycle events

Use this after [sampling the closed backup](README.md). Work locally in a private directory outside Git with network access disabled. Keep the database, manifest, event file, checkpoint, logs and counts there. The timeline includes original IDs and content.

Set `PRIVATE_ROOT` to an existing private directory, `CLOSED_DB` to the standalone SQLite backup and `SAMPLE_DIR` to the output of the historical sampler. Use absolute paths. The optional paired archive is useful for a separate coverage audit. The event builder never copies content, edges, embeddings or dates from a snapshot into the past.

```bash
set -euo pipefail
umask 077
: "${PRIVATE_ROOT:?}" "${CLOSED_DB:?}" "${SAMPLE_DIR:?}"
python3.12 -B -m unittest experiments.local_pilot.test_events
python3.12 -B - "$PRIVATE_ROOT/inputs.json" "$CLOSED_DB" "$SAMPLE_DIR" <<'PY'
import json, sys
from pathlib import Path
out, db, sample = map(Path, sys.argv[1:])
if any((p / ".git").exists() for p in out.resolve().parents):
    raise SystemExit("use a private directory outside Git")
with out.open("x") as f:
    json.dump({"db": str(db.resolve(strict=True)), "sample": str(sample.resolve(strict=True))}, f)
PY
python3.12 -B -m experiments.local_pilot.historical.events \
  --inputs "$PRIVATE_ROOT/inputs.json" --output "$PRIVATE_ROOT/timeline-final.json" \
  > "$PRIVATE_ROOT/timeline-counts.json"
```

If the private input specification already exists, reuse it and run only the event command with fresh destinations. For optional counts against a paired archive, add its absolute path under the `archive` key of the private input specification and append `--audit-archive` to the event command. The audit compares the latest observed body strictly before the backup calendar date with the archived body. Its counts remain separate from the event file. The tool opens the backup in read-only immutable mode after rejecting nonempty WAL and journal sidecars. It creates a new file with mode 0600. It reports counts and suppresses raw exception text.

## What qualifies

* Repeat the sampler's connected components and seeded split, checking the candidate and group counts against the manifest. Remove every calibration and sealed component, including descendants. The builder does not open either held-out case file. Exclude every development and filter-control request by the exact UTC start instant and canonical arguments before interpreting its response. Abort if any requested probe key is missing.
* Require an explicit recognized memory operation with logged success, a session, a valid start and a completion at or after start. Reject missing inputs, failed MCP envelopes, incomplete batch acknowledgments and ambiguous IDs. An observed operation becomes available at completion. Break ties by the SQLite ordering of start and call ID, then by batch position.
* For creation, pair the original request body with the acknowledged memory ID. A single response may carry a structured ID or a recognized text acknowledgment. Batch stores require a complete ordered list of unique IDs, following the [pinned bulk API](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/automem/api/memory.py#L1746-L1747). Reject future source timestamps and obvious redaction markers. Never create a memory from a recall preview.
* Admit edits, directed links, deletes and accesses only for previously observed sources still in the replay. A content edit carries the observed replacement text. Validity changes use `t_valid` and `t_invalid` on create or edit. A relation name alone does not establish an invalidation instant. Never infer a deletion from an absent archive row.
* Treat matching structured ID fetches as direct access observations. Separately label structured results of non-expanded ranked calls as inferred accesses, once per returned ID. The [pinned recall API](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/automem/api/recall.py#L2871-L2889) updates seed access. The MCP client can drop or truncate results. Returned IDs cannot prove the server updated access timestamps or that a human read the memory. Drop inferred accesses in a sensitivity run by filtering the `ranked_return` origin.

## Reading the timeline

The v1 JSON object contains `events` accepted by `Clock(start, [Event(**row) for row in events])`. The UTC `start` and `end` bound recognized successful calls with known times after held-out session removal. They may extend beyond the accepted events. Use each event's `available_at` and `sequence` for chronology. The optional original `timestamp` preserves explicit offsets. If unavailable, the clock starts age at first observed completion. Do not silently fill this gap from a later backup.

`event_metadata[str(sequence)]` holds the evidence origin and any recorded tags, metadata, scope, confidence, edge strength and description. Keep source fields versioned and apply each revision only at its event. Missing fields are unknown. The synthetic clock defaults to importance 0.5 and type Context when absent. Existing tags can be lists or plain strings. The event stream contains no queries, model results, reported recall text or evaluation probes. Add development probes independently, with labels hidden from retrieval.

`counts` counts accepted events. `coverage.nonsealed_calls` counts recognized calls before time and evidence checks, including withheld development probes. `coverage.accepted_calls` counts calls contributing at least one event. The origins and source omissions count individual rows or results, while the unverified-call counters count requests. These denominators differ for batch writes, links and multi-hit retrievals.

The replay covers only the observed portion of the corpus. It excludes unlogged clients and workers, missing source IDs, ambiguous calls and inferred earlier versions. A later archive can quantify coverage by comparing IDs and exact bodies as of its capture time. If the archive lacks a verified UTC offset, report the calendar-day cutoff and the uncertainty. Preserve disagreements as evidence. Historical settings, enrichment state, generated associations and access outside the trace remain unknown. Maintenance and scoring during replay are simulated policy outcomes.
