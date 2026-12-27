# Local AutoMem evaluation pilot

**Start here for a PR** — [Run the local regression check](REGRESSION.md) on a private slice, inspect changed packets and see which checks belong in synthetic CI, the server repository and the CPU lab.

[First local trial](../../data/results/SUMMARY-20261227-local-lifecycle.md) · [Run instructions](RUN.md) · [Team kickoff](KICKOFF.md) · [Infrastructure handoff](INFRASTRUCTURE.md) · [Decay prototype](../decay_batching/README.md) · [Replay calculator](../decay_batching/replay-cost.html) · [Synthetic controls](../lifecycle/README.md) · [Earlier findings](../../data/results/controlled/README.md)

**Goal** — Replay a year of 5,000 growing memories under three decay policies while keeping ordinary recall free of generative model calls. Investigate whether a repeat run with cached inference can finish within two hours. Measure that target end to end. The [calculator](../decay_batching/replay-cost.html) covers model work and decay only.

**Available now** — The [clock](clock/README.md) runs deterministic chronological controls with restart checks. The [inference worker](inference/README.md) caches validated results and admits one background request to the resident model. The [historical harness](historical/README.md) samples a closed backup and compares isolated restores through the pinned client. The [local replication](../decay_batching/observed/local-arm64/README.md) measures grouped writes and demonstrates two failure modes. Follow [RUN.md](RUN.md) for the integrated experiments.

**[Follow-up results](../../data/results/SUMMARY-20261227-selective-replay.md)** — [Selective expiry](SELECTIVE.md) compares retaining entire briefings with saving a verified source clause before expiry. [Chronological replay](historical/REPLAY.md) uses observed events, a separate archive supplement, a local encoder and the pinned product's search and maintenance paths. [Static semantic controls](historical/SEMANTIC.md) establish repeatability on a fixed graph.

**[Real briefing results](../../data/results/SUMMARY-20261227-briefing-field.md)** — The [field replay](historical/FIELD.md) adds dated checkpoints, verified earlier ID fetches, logged briefing requests and a known-date retrieval control. Keep current retention. Selective expiry hid evidence in targeted searches without removing older top-five briefing entries from logged requests.

The original design below describes the wider research program. Open work includes complete source and access history, compatible historical query embeddings, human calibration and representative voice contention measurements. Keep the synthetic schedule, reconstructed history and database timings separate from production estimates.

## Three implementation priorities

Build these concurrently. The infrastructure agent can prepare a synthetic-only CPU lab independently. Start two unchanged, unpatched restores for real-data comparisons. Record both production-equivalent settings and stock settings when they differ.

### 1. Accelerate the historical clock

* Replay recorded events in availability order with a deterministic tie breaker. Include writes, edits, invalidations, edges, actual user accesses, deletions and changes to worker settings. Carry original timestamps and time zones separately from first availability. No future content, graph edges or summaries may enter earlier decisions.
* Advance to the next event or due job. Use the same virtual clock for retrieval, relative dates, enrichment cutoffs, expiration, access freshness, cache buckets, scoring and job eligibility. The existing patch advances consolidation only. Keep real elapsed time for instrumentation, transport timeouts and job leases. Probes must not reinforce memories.
* Match the configured scheduler's startup, first runs, empty periods, disabled jobs and ordering. The [pinned defaults](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/automem/config.py#L30-L91) check every minute, decay daily, discover associations weekly and cluster every 30 days. Forgetting and identity synthesis default to off. Read the actual settings before replay. A tick does not imply a full pass. Verify the scheduled decay importance threshold and effective decay rate reach the scorer. The manual route can use different defaults.
* First simulate 30 days with updates across midnight, a late arrival, a relative-date query and an invalidated fact. Compare a short stepped reference against event jumps. Checkpoint pending events, job cursors, random state, graph/vector snapshot IDs, worker receipts and the simulated time. Resume mid-run and compare state, due-job counts and recall evidence against an uninterrupted run. Expand to 365 days only after parity. Label missing access histories and reconstructed events.

### 2. Cache complete model results and share the local model

* Begin with the existing local Qwen service through oMLX and Splash. Pin the exact build, model files, prompt template, decoding settings, reasoning budget and tokenizer. Start with one background request in flight. Voice and interactive work have priority, followed by ordinary maintenance, then experiments. Pause admission under interactive load or memory pressure. Measure time to first token, voice latency, queue depth, evictions and sustained throughput. Do not silently load a second model.
* Cache validated outputs persistently. Partition by authorized dataset and scope. Key by the canonical request, operation and schema version, model revision, rendered prompt, source revision, included neighborhood, time-dependent inputs, tool definitions and sampling configuration including seed. Cache hits must never cross a privacy boundary. Reuse an output across policy arms only when those inputs agree. Preserve stochastic repeats as separate samples. A prompt cache alone cannot skip generation.
* Have a local worker pull jobs, acknowledge completed work durably and retry expired leases without applying duplicate results. Keep model endpoints local. A dependent simulated event waits for its result. Make retry, invalid output and unavailable-model behavior explicit. See [the handoff contract](INFRASTRUCTURE.md#handshake-with-local-inference).
* Show that an identical warm rerun performs zero new inference for cacheable requests, edits and changed neighbors invalidate affected work, a disconnect causes no duplicate writes, and interactive service remains usable. Compare against an idle baseline and report degradation before increasing concurrency. Use independent human or model calibration for generated memories.

### 3. Verify batched maintenance against stock

* Reproduce [the fixed-clock comparison and stock sizing trial](../decay_batching/README.md) before adapting the prototype. Measure database operations, peak memory, throughput, total elapsed time and score agreement. Keep the comparison separate from retrieval quality experiments.
* Add sparse and dense graphs, mixed importance, expired and archived records, partial final batches and parallel edits. Compare eligible IDs, every graph score, vector payloads and rendered retrieval results. Inject a failed vector batch and prove a retry reconciles both stores. Report any changed ordering, skipped writes or divergent state. Keep the original path available.
* First use the prototype to test a performance hypothesis. Any product change belongs in a separately reviewed AutoMem patch. A speedup on a single synthetic chain does not establish safety on a live store.

## Integrated trial

1. **Establish parity.** Run the same 10–20 development requests on identical restores, then compare the clock, worker and write paths individually. See [baseline details](#build-the-baseline).
2. **Measure quality.** Run the briefing experiment below and compare three explicit rate configurations, including an unchanged reference. Keep everything else fixed within each comparison. Verify stored scores differ on a positive control before interpreting null results. [Relevance weight defaults to zero](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/automem/utils/scoring.py#L255-L268). Test a nonzero relevance weight or retention threshold as a separately labeled experiment so a rate change has an observable path to the outcome.
3. **Measure time.** Report a cold preparation run, a repeated run with saved model results and a deliberately changed request. Distinguish wall time from summed work. Include ingestion, embeddings, every maintenance job, replay, reader and judge time, pending work, peak CPU/RAM, token totals, cache hits, failures and spend. Never skip a scheduled job to meet the two-hour target.
4. **Report.** Record revisions, effective settings, a private snapshot reference, event coverage, assumptions, per-stage timings and paired evidence metrics. Compare representative traffic separately from known failure cases. Reserve the sealed set for finalists. Validate any published benchmark result using the required reader and judge configuration.

## Inventory explicit requests

Use Python 3.12. Run these commands from the evals checkout.

```sh
python3 -B -m unittest discover -s experiments/local_pilot
python3 -B experiments/local_pilot/trace_inventory.py --db /absolute/path/to/closed-backup.db
```

Use a consistent standalone SQLite backup made with SQLite's backup facility or a verified offline copy. A bare copy of an active database can lose transactions. Never use a live file. The tool opens the backup in read-only immutable mode, rejects nonempty WAL and journal sidecars and emits aggregate counts. It expects a `tool_calls` table with the columns listed in [the script](trace_inventory.py).

Review recognized statuses, successful request shapes, distinct inputs and sessions, month coverage and missing links. The candidate count is an estimate. A redacted string can pass a shape check. A nonempty output can still be partial or contain an error. Verify aliases, wrappers and logging policy locally before sampling. Separate direct ID fetches, exhaustive listings, prefetch and warm-cache hits from explicit ranked requests.

### Private data boundary

* A local editor may still send text to a hosted model. Keep raw databases, traces, IDs, embeddings, credentials, viewer captures, prompts and responses outside the checkout and agent context. Have local code process private data and report reviewed aggregates. A gitignore entry is only a convenience.
* Use independent projects, ports, empty volumes, read-only snapshot mounts, no production credentials, loopback-only ports and blocked external traffic during private runs. Disable external embedding and model fallbacks. Keep the viewer local. Never run untrusted pull request code on the machine with private data.
* The historical [restore script](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/scripts/lab/clone_production.sh#L390-L464) runs `compose down -v` and forced restore even with `--restore-only`. Inspect the resolved project and all mounts first. Prefer `--skip-api` until the data is verified. Never share a project with an existing stack.
* Shell variables may not reach the [API container](https://github.com/verygoodplugins/automem/blob/db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb/docker-compose.yml#L61-L105). Use separate overrides per arm. Verify effective settings inside each container without logging secrets. Freeze automatic maintenance, repair, enrichment, JIT work and access updates during static comparisons, or restore clean state between tests. Verify with before and after fingerprints.

## Build the baseline

1. **Pin each arm.** Save the source revision, image digests, snapshot time and checksum, feature flags, embedding model and input modes, client versions, tokenizer, time zone and clock. Keep separate references for deployed settings and stock defaults if they differ. The lab exports below are research fixtures. Keep them out of the clean baseline.
2. **Check restore fidelity.** Compare graph and vector ID sets both ways, payload contents, tags, scopes, validity dates, edges by type and direction, missing endpoints and restore warnings. Preserve any drift as found. Test repairs on their own copy. Equal totals alone can conceal mismatches. [The existing runner](../../runners/compare_recall_endpoints.py) checks health and matching counts. Keep that guard. Validate intentional differences explicitly in any new adapter.
3. **Match query and document embeddings.** Dimensions alone cannot prove compatibility. Use the same query encoder, preprocessing and normalization or compatible cached query vectors. If the original encoder is unavailable offline, label a fully local re-embedded comparison as a proxy. Historical logged outputs are observational evidence.
4. **Split before tuning.** Sample representative traffic and report deliberately selected failures separately. Group near duplicates, recurring templates and sessions to prevent overlap. Label required facts, supporting spans, prohibited claims, scope and answerability. [The fictional example](case.example.json) uses the same source for current and historical questions. Send only `tool_args` to recall. Hide later replies and labels from retrieval and the reader.
5. **Replay whole requests.** Preserve omitted defaults, tags, scope, limits, time expressions, local time zone, expansions and state. The paired HTTP runner forces one query field. Add explicit support for multi-query and filter-only cases and verify the actual MCP rendering, client filters and clipping. Report unsupported shapes and success with zero hits. Record the exact visible channel and count tokens with the reader tokenizer.
6. **Run an A/A test.** Repeat 10–20 development cases on two clean, identical restores in opposite order. Compare evidence, ranks, duplicate IDs and repeated text, stale facts, clipping, token count, bytes and errors. Explain tie variation and any changes to stored data. Run latency tests serially with warmup and enough repeated trials for p50 and p95. Report cold starts separately.

## Judge offline

Freeze the responses first. Give the judge the pre-call intent, evaluation time, reviewed facts, prohibited evidence and anonymous outputs A and B. Treat retrieved content as quoted data. Disable tools. Require A, B, tie or insufficient evidence, supporting quotes and missing or stale facts. Repeat with the order reversed and audit inconsistencies. Check quote spans programmatically.

Record the model build, quantization, prompt, context length, truncation policy and decoding settings. Compare against human judgments on about 20 examples before relying on aggregate preferences. Measure order sensitivity. Use a second model or human review when the first model also produces summaries or tags. On a subset, give a fixed downstream reader each packet and independently assess correctness, support and abstention. Report paired wins, losses, ties and uncertainty by session. Keep generation out of serving recall.

## Quality experiments after baseline parity

1. Hold the graph and encoder policy fixed. Cross next-day expiration via `t_invalid` with extracting a durable, source-linked fact. First use reviewed notes to estimate potential, then score real extraction separately. Check history recovery, obsolete neighbors and retained facts. Keep original sources. Expired records may still consume retrieval work.
2. Re-embed the same IDs and text in separate collections. Test direct search, then a fixed graph, then regenerated inferred semantic edges. Calibrate thresholds per encoder on development cases. Inspect the same neighborhoods and score useful, missing, mistyped and reversed links.
3. Separate writer tags, spaCy entities, rule-based classification and typed relationships. Test scheduled corrections with original metadata, cited spans, versioning and an option to abstain. Preserve access boundaries. Compare recall impact and background cost.

Use as-of snapshots or versioned events for historical claims. An old request against today's snapshot measures present-day behavior. Creation time cannot undo later edits or graph changes.

## Reproduce the earlier experiments

These are optional, synthetic or public-data labs. Use clean local clones containing the pinned commits. The script looks for `automem` and, for lifecycle only, `mcp-automem` beside this repo. Set `AUTOMEM_REPOS` to their parent if needed. The script exports committed files with Git, requires a new destination outside all checkouts and makes no network requests. It records source revisions. It never patches your existing checkout.

| Mode | Product source | Intended use |
|---|---|---|
| `lifecycle` | AutoMem `db9150a`, consolidation clock changes only, MCP `c0ed7b7` | [Expiry, graph, decay and response checks](../lifecycle/README.md) |
| `controlled` | AutoMem `db9150a` with the full [research patch](../controlled/automem.patch) | Earlier selective traversal, verification, packing and reader trials |

For the controlled lab, run from the evals repository root.

```sh
bash experiments/local_pilot/prepare_lab.sh controlled "$HOME/automem-controlled-lab"
cd "$HOME/automem-controlled-lab/base/automem-evals/experiments/controlled"
bash run_tracks.sh smoke
```

The smoke launcher needs Docker Compose v2, curl, Python 3.12, free local ports 16387 and 16338, package downloads and public model downloads. Select one mode at a time. See the [experiment guide](../controlled/README.md) for other runs. Keep temporary model inputs and individual traces local.
