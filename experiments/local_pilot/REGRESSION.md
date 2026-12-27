# Running a recall regression check

The pilot branch holds the Mac harness, synthetic CPU lab and nightly runbook. The server owns the batching flag, deployment and rollback. Changes to the lab schedule or its source pins require a separate operator action.

| When | Where | What passes |
|---|---|---|
| An evals pull request changes the harness | [Synthetic workflow](../../.github/workflows/synthetic.yml) | Six offline suites pass, with counts and skips reported. New fixtures exercise both a known pass and an intentional failure. |
| A server pull request changes recall | Server synthetic workflow | Compare the proposed merge against its base using identical public inputs. Investigate changed results before considering private access. |
| Both server commits have been reviewed | Mac, command below | A fresh base and candidate produce repeatable results on the same development slice. Review each changed packet privately. |
| A change affects maintenance | Server fixtures, then the Mac | Check flag off, flag on, partial delivery, restart and concurrent edits. Require post-maintenance score, graph, vector and recall comparisons. The read-only check below cannot exercise writes. |
| A release candidate is ready | Mac | Repeat on the full reconstructed checkpoint. Use the [as-of replay](historical/FIELD.md) for historical claims and the [annual trial](historical/REPLAY.md) for capacity. |
| Nightly at 03:00 UTC | [CPU lab](lab/README.md) | Compare and time the existing pinned synthetic workload. Keep manual timing clear until 03:20 UTC. A successful nightly says nothing about a new PR head. |

## Trusted local comparison

Start with the prepared [private field inputs](historical/FIELD.md), checked corpus cache and pinned MCP environment. Reuse the same input locator as the field run. Use the local Docker context and cached images. Only run already reviewed and trusted code, including the evals checkout. The exported server modules execute on the Mac and have the privileges of the operator. A full Git hash pins the code. It cannot certify that the code is safe. Never wire this command to incoming PRs, CI secrets, a remote worker or production.

Run from the evals repository. Set `PRIVATE_ROOT` to the prepared owner-only directory, and `INPUTS` to its absolute input locator. The initial comparison below uses the pilot pin and the server commit that added synthetic recall CI. Their exported Python sources agree. Substitute two reviewed, locally available full server commit hashes to check a candidate.

```bash
set -euo pipefail
umask 077
: "${PRIVATE_ROOT:?}" "${INPUTS:?}"
base=db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb
candidate=b221adcfb3f6b8bcfb05fe3432c11a91335d485a
run=$(mktemp -d "$PRIVATE_ROOT/check.XXXXXXXX")
nice -n 10 "$PRIVATE_ROOT/env/bin/python" -B \
  -m experiments.local_pilot.historical.regression \
  --repo ../automem --root "$PRIVATE_ROOT/field" --inputs "$INPUTS" \
  --output "$run/result" --reviewed-base "$base" --reviewed-candidate "$candidate" \
  > "$run/run.log" 2>&1
```

By default the runner keeps the eligible briefing cohort plus a deterministic background to reach 512 memories and all edges between retained endpoints. Pass `--full` to keep the entire terminal reconstruction. The static study preserves observed revisions through the final time. It can include information from after an earlier request. It cannot reconstruct previous answers or prove relevance.

Each arm runs in a fresh process with a clean environment, two network-disabled databases and a pinned product export. The harness injects the virtual clock at reviewed recall sites. It verifies source vectors, text, access, validity and directed links before and after the probes. Query vectors for new controls are computed once locally and shared. No generated answer, remote encoder, scheduled job or live credential is involved. Both arms run every request twice with reversed order. The exact packet comparison excludes only the top-level structured query duration.

| Exit | Meaning | Follow-up |
|---|---|---|
| 0 | All normalized packets matched | Retain the private comparison, receipts and evidence. This establishes repeatability for this workload. |
| 1 | At least one packet changed | Inspect the listed indices in both packet files. Classify gains, losses and rendering-only changes. Require an explicit rationale for an intended change. |
| 2 | Invalid or incomplete comparison | Inspect private logs. Check revision, cache, image and clock compatibility. Repeat in a fresh directory. Never count an incomplete run as a match. |

Keep all outputs outside Git, including logs, digests, counts, review forms and source exports. Each arm has a receipt. The final `comparison.json` records the commits and harness fingerprint. The [offline reviewer](historical/regression_review.py) creates `evidence.json` and blinded forms in both orders. Matching packets need only one set of forms. Keep the order key separate.

## What the controls mean

* Replay logged development requests unchanged. Keep calibration and sealed requests out.
* Select up to twelve short pre-call user questions ending in a question mark. Compare history up to the call with the seven days before it. The question can be unrelated to the tool call. Count extractive reader quotes and empty packets. Only independent labels can establish answer quality.
* Separately ask for a briefing by weekday near a calendar date displaced by two days. The question contains no source text or ID. Compare unbounded history with a seven-day window centered on the approximate date. Verify the source ID and a held-back seven-word passage in that same visible result. Check all returned creation dates against the requested bounds. A date resolves to only one eligible briefing in this control.

A window helped on the approximate-date controls and reduced quote availability on the unconstrained questions. Use a date supplied by the caller when present. Keep general recall and retention unchanged.

## Before broad rollout

1. Land the unified evals branch after privacy review and hosted synthetic CI. Keep future candidate runs as private receipts under one harness version. Open an experiment branch only when the code changes.
2. Run the server PR at its reviewed merge base and proposed merge. First establish flag-off repeatability. Separately test the enabled writer on disposable copies with concurrent access, crash recovery and a measured rollback. Record resource use and read latency as well as maintenance time.
3. Establish an independent human reference set with [blinded review](historical/README.md#reader-and-independent-review), validate quotes and resolve order disagreements. Freeze the reviewed cases before setting quality thresholds.
4. Promote a separately reviewed synthetic workload to the VPS only after those checks. Retain the current pin for comparison. Private snapshots, queries and results stay on the Mac.
