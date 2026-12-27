# Historical coverage and selective expiry on real briefings

This experiment asks two separate questions. How much previously displayed evidence can we put back into the corpus by the time of each request? What disappears when a daily briefing leaves current recall?

Use the [annual replay](REPLAY.md) for capacity. This study fixes the observed graph at each call and varies only validity. Disabling scheduled maintenance isolates the immediate effect of filtering. These runs cannot establish the downstream effects of changed access, consolidation or enrichment.

## Admitting historical sources

[Prepare the private sample](README.md) and [local semantic control](SEMANTIC.md) first. Use an immutable AutoHub backup and an owner-only locator with an explicit index of authorized paired archives. Keep all files, inputs, prompts, rendered results, counts and timings outside Git and hosted model context.

1. [Validate the archives](field_inputs.py). Require matching capture stamps, counts, source IDs, graph and vector bodies, and resolved edge endpoints. Check the latest archive against the earlier private manifest. Each calendar day without an offset becomes admissible at midnight UTC two days later. The probe must be strictly later. Ties on the same admission day use the last capture stamp.
2. Keep the original development sample intact. Add at most 60 current requests with briefing or daily-context wording in the query or tags. Use a fixed hash order, one extra call per UTC day and root session. No returned hit, answer, latency or review label selects a request. Exclude calibration and sealed components, the original development and filter-control sessions, unsupported inputs and unparseable request times. The supplemental cohort deliberately oversamples the topic. Templates can repeat.
3. [Reconstruct observed events](events.py) separately for each checkpoint. Remove all measured requests before deriving access events. Successful earlier direct ID fetches can supply a missing body only when the structured ID matches, the mode is explicit, the result is complete, and creation and revision times are consistent. Missing bodies, truncation indicators and ambiguous or redacted results fail the source check. Never promote a ranked preview. A fetch first makes the body available at completion, even if its reported creation was much earlier.
4. Insert all eligible additional sources from the single latest admissible archive at its boundary. Keep previously observed bodies. Apply later eligible edits, links and access observations in order. A newer archive may omit older IDs. Start fresh for each checkpoint and leave the reason for an absence unknown. A stored property can reflect other clients or prior requests in the archive. Removing probes from the log cannot reverse that state.
5. The [coverage report](field_report.py) counts prior top-five slots and repeats up to the smaller multiplicity on each side. It partitions source text into exact body, visible prefix before an ellipsis, other verbatim excerpt, unresolved text and unavailable ID. The comparison uses the latest admitted version strictly before the request. An excerpt can match while other parts differ. Earlier responses are observations and carry no correctness label.

## Expiry treatment

The [synthetic rule](../SELECTIVE.md) needs a writer-supplied weekday, project and transient action. Audit those fields separately. No extraction was requested from private text. Missing trusted structure leaves the synthetic policy inactive.

The [field policy](field_policy.py) is a separate exploratory rule. Only acknowledged creation events with the daily-context metadata type, a metadata date equal to the UTC completion date, the expected briefing header and no existing validity restriction or archive flag qualify. Other mentions of the word “briefing” stay untouched.

| Arm | Validity intervention |
|---|---|
| Baseline | Keep existing validity unchanged. |
| Day | End current visibility 24 hours after the store completes. |
| Week | End current visibility after seven elapsed days. |
| Selective | At seven days, require “today” or “tonight”, no listed durable or uncertain cue, and a later dated briefing with the same first header word before the deadline. |

The header word is only a grouping heuristic. It cannot authenticate the writer, person or scope. The English cue list was informed by local aggregate counts. No absence of a word proves the absence of a durable fact. A source change before the deadline cancels the action. A subsequent edit removes the intervention at later probes. Probes precede completions and deadlines at equal times. No synthetic rule, field treatment or automatic preference should change product behavior based on this study.

[Replay](field_run.py) uses a fresh network-disabled project for each checkpoint and the same pinned client, Flask route, local BGE encoder and virtual clock as the chronological study. All document and query features are prepared in a private [cache](field_cache.py) bound to the input plan and model. The replay opens the cache read-only. Clock advancement applies known events only. There are no scheduled jobs, generative calls, remote endpoints or paid providers.

For each instant, run the unchanged requests, apply the three interventions in alternating order and restore the original state. Only the validity end changes in the two stores. Verify the affected IDs, content, access and expiry after each change. Abort and discard the isolated project on any mismatch. Repeat the baseline in reverse request order and require identical ranks, previews, rendered text and token counts. Final readback covers all source vectors, paged source nodes and directed links. This design does not test concurrent writes or atomic rollback.

## Interpretation

- Keep the original development calls and the briefing-focused calls separate. Count ordered top-five changes, old briefing slots and empty responses. An old briefing is one of the eligible sources older than seven days. Age alone says nothing about usefulness. A replacement can be worse than the displaced result.
- The [extractive reader](OBSERVED.md) uses only displayed text. Omit calls without a usable question or pre-call intent from reader comparisons. Count quote changes separately from answers no longer visible. Neither is an independently calibrated quality judgment.
- At the final time, query an early seven-word passage of each eligible source in current and history modes. This deliberately favorable retrieval control uses real text. Keep its results separate from observed user behavior. Count exact original IDs, exact passages, and losses relative to baseline. Expiry preserves the underlying source. Recovery still depends on ranking, truncation and the caller selecting history.
- Count later explicit ID fetches, new links and inferred ranked returns after hypothetical deadlines independently. Prior ranked returns cannot establish that someone needed the evidence. The run does not simulate how users might have changed their requests.
- The private review form shows every real baseline versus selective text difference twice, with the sides reversed and no arm labels. Keep the order key separate. Compare each visible response with the request, cite missing evidence and record uncertainty. This is a targeted audit. Do not extrapolate its selection rate to ordinary traffic or treat unfilled forms as votes.

## Reproduce locally

Start from the repository root with the approved private workspace, pinned Python environment, local Docker Desktop, cached images and read-only input locator from the semantic control. Use fresh output directories. Never point at a live SQLite database. Redirect all stdout and stderr into the owner-only workspace.

```bash
set -euo pipefail
umask 077
export PYTHONHASHSEED=42
py="$PRIVATE_ROOT/env/bin/python"
input="$PRIVATE_ROOT/semantic/inputs.json"
root="$PRIVATE_ROOT/field"
trial="$PRIVATE_ROOT/field-run"
"$py" -B -m unittest experiments.local_pilot.test_field
nice -n 10 "$py" -B -m experiments.local_pilot.historical.field_inputs \
  --inputs "$input" --output "$root" > "$PRIVATE_ROOT/prepare.log" 2>&1
for mode in documents queries; do
    flags=()
    if [[ $mode == queries ]]; then flags+=(--queries); fi
    nice -n 10 "$py" -B -m experiments.local_pilot.historical.field_cache \
      --inputs "$input" --root "$root" "${flags[@]}" > "$root/$mode.log" 2>&1
done
nice -n 10 "$py" -B -m experiments.local_pilot.historical.field_run \
  --inputs "$input" --root "$root" --output "$trial" --repo ../automem \
  > "$PRIVATE_ROOT/field-run.log" 2>&1
"$py" -B -m experiments.local_pilot.historical.field_report \
  --inputs "$input" --root "$root" --trial "$trial" --output "$PRIVATE_ROOT/field-results" \
  > "$PRIVATE_ROOT/field-report.log" 2>&1
```

Keep `summary.json`, `observations.json`, `review.json`, `order.json` and every input and store receipt private. For a fresh repeat, reuse the prepared inputs and read-only cache with a different trial and report directory.

## Known-date history control

The passage search alone recovered few original sources. This prompted a separate diagnostic. Rebuild the last checkpoint, retain the original synchronization boundaries, then repeat the exact history questions before applying a UTC day filter. The day comes from the briefing writer's metadata and must agree with the store date. No ID or answer is added to the request. This is a favorable control for a caller who knows which day to investigate. It says nothing about how often a caller has that information.

```bash
nice -n 10 "$py" -B -m experiments.local_pilot.historical.field_run \
  --inputs "$input" --root "$root" --output "$PRIVATE_ROOT/field-dated" \
  --repo ../automem --dated > "$PRIVATE_ROOT/field-dated.log" 2>&1
"$py" -B -m experiments.local_pilot.historical.field_report \
  --inputs "$input" --root "$root" --trial "$trial" --dated "$PRIVATE_ROOT/field-dated" \
  --audit-sources --output "$PRIVATE_ROOT/field-audit" > "$PRIVATE_ROOT/dated-report.log" 2>&1
```

The report verifies that the final source and graph digest, decisions, encoder, product and image pins match the first run. It checks each request against the writer date and every returned creation time against the requested day. Read the repeat differences, number of distinct days and single-result cases before interpreting gains. The known-date control compares unchanged and selective visibility only. The original request wording and embedding remain fixed.

## Missing sources

The optional `--audit-sources` step runs after scoring. It verifies the archive inventory again and accounts for each missing slot in the recorded top five. A prior log entry, a held-back record in the selected checkpoint or an earlier checkpoint that still contained the ID would merit investigation. For the remaining IDs, the audit distinguishes a checkpoint that became admissible too late, a later log entry with no checkpoint, and absence from both. The log includes accepted complete ID fetches. An archive takes precedence when both sources arrive too late. Availability exactly at the request time counts as too late. Keep the aggregate separate from the inputs. No information discovered here may be used to backfill a request.
