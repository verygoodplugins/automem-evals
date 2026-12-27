# Chronological product replay

This trial asks whether a year of scheduled maintenance, local semantic search and real client rendering fits the two-hour budget on one machine. It uses two distinct histories. The first is limited to accepted, time-stamped tool activity. The second adds enough sources from one verified archive to reach 5,000. Treat it as a capacity measurement. The closed backups cannot reconstruct exact production state.

Keep all private inputs, outputs, counts, manifests, prompts, packets, embeddings, SQLite files and timing logs outside Git and hosted model context. Run these commands on the authorized Mac. Use a private local directory on one filesystem. The launcher accepts no remote endpoint. It creates fresh random projects, verifies network isolation, restricts socket connections to their loopback bridges, and removes its own containers and volumes on exit. All inference is offline CPU embedding with fixed BGE assets. The private reader is extractive. No private text goes to a generative model.

## Inputs and scale

1. Prepare the [paired restores and samples](README.md) from a closed SQLite backup and paired local graph and vector archive. Complete the [static semantic control](SEMANTIC.md). That creates the owner-only locator, including the tokenizer, reference manifest, local client, model assets and document cache.
2. Generate the [log-derived event stream](EVENTS.md) using the same locator. A write is first known at its successful completion. Partition first. Withhold calibration and sealed groups and remove evaluation probes from inferred access. Omitted events remain unknown.
3. [Cohort preparation](cohort.py) uses the development cases and a private, content-addressed SQLite vector cache. The key includes the digest of the complete timeline and development file, encoder revision, assets, dependencies, input mode, operation and exact text. Preparation may compute future features. Neither a source nor its vector can enter either store before availability. The measured command opens the cache read-only and aborts on a missing request.
4. For the 5,000-source run, add the difference between 5,000 and the observed source count. Eligible backup records must have usable timestamps, must be absent from the log at the admission boundary and must be unarchived. Sort by a hash of the fixed seed 42 and ID. Reject collisions with later creations. Never select by query, hit, answer, importance or outcome. The date stamp lacks an offset, so eligibility begins at UTC midnight two calendar days after the archive date. Preserve original source age, available access and revision times, validity, type, tags, confidence, metadata and importance. A future invalidation explicitly present at that point can expire the source later.
5. The supplement contributes only observed memory-to-memory edges involving added sources with both endpoints already available. It keeps direction, type and strength. Parallel copies of the same directed type collapse. No snapshot property overwrites a previously observed source. A difference between an earlier record and a later archive does not prove a deletion. Entity nodes, unobserved background traffic and historical enrichment versions are unavailable in this reconstruction.

## Run

Use the repository root, an already populated local Docker image cache, the pinned sibling product commit and the private Python 3.12 environment. The locator from the static trial is sufficient. Each requested output directory must be new unless it holds just the prepared cache or a completed preflight. Existing results are never used as a new timing.

```bash
set -euo pipefail
umask 077
export PYTHONHASHSEED=42
py="$PRIVATE_ROOT/env/bin/python"
input="$PRIVATE_ROOT/semantic/inputs.json"
timeline="$PRIVATE_ROOT/timeline-final.json"
"$py" -B -m unittest experiments.local_pilot.test_replay
"$py" -B -m experiments.local_pilot.historical.events \
    --inputs "$input" --output "$timeline" > "$PRIVATE_ROOT/event-counts.json"
root="$PRIVATE_ROOT/cohort"
add=$("$py" -B -c 'import json,sys; print(5000-json.load(open(sys.argv[1]))["counts"]["create"])' "$timeline")
nice -n 10 "$py" -B -m experiments.local_pilot.historical.cohort \
    --inputs "$input" --timeline "$timeline" --output "$root" --add "$add" \
    > "$PRIVATE_ROOT/preparation.log"
for mode in reference optimized; do
    flags=()
    if [[ $mode == optimized ]]; then flags+=(--skip-equal); fi
    nice -n 10 "$py" -B -m experiments.local_pilot.historical.replay \
        --inputs "$input" --repo ../automem --timeline "$root/combined.json" \
        --output "$root/check-$mode" --days 30 --arm stock "${flags[@]}" \
        > "$root/check-$mode.log"
done
"$py" -B - "$root" <<'PY'
import json,sys
from pathlib import Path
root = Path(sys.argv[1])
a,b = [json.loads((root / ("check-" + mode) / "result.json").read_text())
       for mode in ("reference", "optimized")]
for field in ("state", "score_trace", "events", "jobs"):
    if a["stats"][field] != b["stats"][field]:
        raise SystemExit("preflight state mismatch")
for left,right in zip(a["observations"],b["observations"],strict=True):
    for field in ("index","ranks","evidence","visible","tokens","bytes"):
        if left[field] != right[field]:
            raise SystemExit("preflight evidence mismatch")
PY
nice -n 10 "$py" -B -m experiments.local_pilot.historical.benchmark \
    --repo ../automem --inputs "$input" --timeline "$root/combined.json" \
    --root "$root" --measure > "$root/benchmark.log" 2>&1
```

For the independent log-only comparison, use a second empty directory and fresh stores. The first policy populates the cache. Timing this sequence includes cache preparation and can overlap other local work. For a strict cache-only comparison, first use the cohort command without `--add` and omit the first arm's preparation flag.

```bash
root="$PRIVATE_ROOT/log-only"
mkdir -m 700 "$root"
for arm in stock slow fast; do
    flags=()
    if [[ $arm == stock ]]; then flags+=(--prepare); fi
    nice -n 10 "$py" -B -m experiments.local_pilot.historical.replay \
        --inputs "$input" --repo ../automem --timeline "$timeline" \
        --output "$root/arm-$arm" --arm "$arm" "${flags[@]}" > "$root/$arm.log" 2>&1
done
nice -n 10 "$py" -B -m experiments.local_pilot.historical.benchmark \
    --repo ../automem --inputs "$input" --timeline "$timeline" \
    --root "$root" --sources "$((5000-add))" > "$root/report.log"
```

## Interpretation and verification

[Replay](replay.py) runs each policy in its own process. It exports the pinned product locally and checks the clock call sites before replacing only those in the export. This covers relative dates, recency, validity, association timestamps, cluster timestamps and consolidation. Store timeouts and elapsed timers stay on real time. At equal instants a probe runs before completions, then maintenance follows the scheduler's order. The extra history preceding the last 365 days supplies initial state. The measured wall time includes this lead-in.

Events apply in order. The worker coalesces changes between externally observable boundaries and flushes before each probe, scheduled job and final verification. Ingest uses canonical vector payloads and direct graph writes. It does not simulate HTTP write latency or undocumented asynchronous enrichment. Missing importance and type use 0.5 and Memory. Time, memory scope and client defaults must be treated as reconstruction assumptions where inputs are missing.

The fresh scheduler applies the three rates 0.010, 0.005 and 0.020, holding the remaining defaults fixed. The pinned scorer computes every eligible score with relationship counts prefetched. In the 5,000-source run only, the exclusive writer can omit exact repeats of its own last acknowledged score. Upserts carry that score forward. Unmatched vector operations or partial acknowledgements abort the run. This optimization assumes exclusive ownership for the entire replay. It is unsafe to reuse on a live graph.

Final verification compares each source ID, content, access time and relevance across both stores. It checks every stored embedding against its frozen document vector to within 0.000001 per coordinate. The graph check compares every explicit directed link with the event stream and verifies each summary's number of source links. Separate digests cover final graph state and the sequence of all decay scores.

The first scale trial exposed a 10,000-row cap on a single graph query. Its edge digest was incomplete. A disposable graph with 10,501 links reproduced the cap. The verifier now reads pages of 2,000 edge IDs, checks each range and reconciles the result with a database count. This assumes a fresh graph without deletions. Gaps fail the run. Use the repeat with complete readback for timing and store verification.

The product performs weekly association discovery on real vectors, using the earliest eligible timestamp and ID order as a reproducible substitute for random sampling. Each sample's existing links are prefetched before discovery. Monthly clustering uses product cosine similarity and connected components. Cluster IDs depend on membership and simulated time. These choices stabilize comparisons but can change the mix of selected memories. The experiment leaves forgetting, identity synthesis, repair and access reinforcement by evaluation probes off. Summaries are graph-only as in the pinned path.

The pinned MCP client constructs requests, invokes the in-process Flask recall route and renders responses. The harness verifies argument serialization and counts completed vector searches. It stores the complete visible channel and token counts for each development index. The [report](benchmark.py) checks matching inputs, schedules, source availability, rate effects and packet digests before running the [observational reader](OBSERVED.md). No later responses serve as ranking inputs. Match with archived outputs measures stability, not relevance or answer quality. Independent human review is still needed.

Inspect `evaluation/benchmark.json` locally. The `measured_s` timer covers serial processes including startup, cleanup, the lead-in, full simulated year, all policy arms and the final reader and agreement check. Separate cache preparation, image acquisition, human review and the 30-day checks are excluded. The per-arm `last_year` records only the last 365 simulated days. Sync time is nested inside job and probe totals. Do not add these overlapping counters. A report-only invocation supplies per-process and evaluation times but does not reconstruct a continuous wall measurement.

## What changed in the client

Run the [packet comparison](packet_diff.py) after the timer stops. The optional second directory must be a fresh replay of the same input and policy settings. Use a copy of the prepared vector cache, the same timeline and fresh stores.

```bash
# Use the original timeline for log-only runs and the combined one for scale.
"$py" -B -m experiments.local_pilot.historical.packet_diff "$root" \
    --inputs "$input" --timeline "$root/combined.json" > "$root/evaluation/changes-with-sources.json"
"$py" -B -m experiments.local_pilot.historical.packet_diff "$root" --repeat "$second" \
    > "$second/evaluation/repeat.json"
```

The comparison checks the saved packet against the original digests. It counts ordered top-five differences separately from changes deeper in the list. `relation_count_only` requires identical structured rows and text that differs only in the relation counts immediately before ID lines. `budget_prefix_only` requires equal totals, a documented omission and an exact ID prefix. It makes no claim about the order of invisible rows. A different number of displayed results can arise when a relation changes how much of the response fits. Always compare the frozen reader answers as well as the ranks.

The optional timeline and locator partition every recorded top-five slot into an absent source ID, one admitted too late, or one admitted before the call. A completion at the exact call time counts as late. Within the last group, `shared` counts repeat appearances in the stock top five, up to the smaller multiplicity on each side. Admission alone cannot establish that the same version was current, in scope or eligible. Never treat missing sources as ranking failures. Only the original calls with usable recorded outputs contribute to this analysis.
