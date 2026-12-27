# Local AutoMem evaluation pilot

[Team kickoff](KICKOFF.md) · [Synthetic lifecycle diagnostics](../lifecycle/README.md) · [Controlled graph and reader results](../../data/results/controlled/README.md) · [Earlier experiment guide](../controlled/README.md)

**Start with two identical restores.** If the same query produces different evidence on two unchanged copies, measure that variation before attributing a difference to a new policy.

This branch includes a read-only inventory, fictional labeling examples, the earlier research code and aggregate results, and two reproducible lab exports. The private sampler, exact client replay, snapshot parity checks, judge calibration and full historical clock are local team tasks. No production backup, traces, model weights, secrets, hosted jobs or automatic PR benchmarks are included.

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

## Experiment order

1. Hold the graph and encoder policy fixed. Cross next-day expiration via `t_invalid` with extracting a durable, source-linked fact. First use reviewed notes to estimate potential, then score real extraction separately. Check history recovery, obsolete neighbors and retained facts. Keep original sources. Expired records may still consume retrieval work.
2. Re-embed the same IDs and text in separate collections. Test direct search, then a fixed graph, then regenerated inferred semantic edges. Calibrate thresholds per encoder on development cases. Inspect the same neighborhoods and score useful, missing, mistyped and reversed links.
3. Separate writer tags, spaCy entities, rule-based classification and typed relationships. Test scheduled corrections with original metadata, cited spans, versioning and an option to abstain. Preserve access boundaries. Compare recall impact and background cost.
4. Replay availability, edits, invalidations, edges, user access and scheduled work on one clock. Advance relative-date parsing and retrieval along with jobs. Keep probes from counting as user access. An old request against today's snapshot measures present-day behavior. Creation time cannot undo later edits or graph changes. Use as-of snapshots or versioned events for historical claims. Label incomplete histories as reconstructions.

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
