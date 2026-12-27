# Historical controls

The original filter-only restore check is the first step. Follow it with the [fixed-encoder static trial](SEMANTIC.md), [observed event reconstruction](EVENTS.md), [chronological product replay](REPLAY.md) and [offline reader comparison](OBSERVED.md). The first check preserves archived vectors. The semantic trials use separate stores with a fixed local BGE encoder on both sides.

The local A/A run restored the same graph and vectors twice. Both restores matched the archive and remained unchanged after the probes. The client returned the same ranked IDs, evidence, rendered text, bytes and tokens on every repeat, including successful empty responses. The source stores agreed on the memory identifiers but differed in some tags, scope, validity fields and relevance. Missing fields count as differences. Preserve those differences until a separate repair trial explains them.

This comparison covers explicit tag and time controls against one static snapshot. Its clock is the local run time in UTC. The snapshot predates some requests and incorporates edits after other requests. The backup has no verified compatible query encoder. These controls can establish repeatability. They cannot establish historical correctness, production configuration parity or semantic retrieval quality.

## Prepare a private lab

Use a trusted local machine with Python 3.12, Node 24, a local Docker socket and the reviewed source revisions. Keep the workspace, dataset and reports outside Git. Set `PRIVATE_ROOT` to a new absolute directory on private local storage, `MCP_REPO` to a trusted local mcp-automem checkout, and `TOKENIZER` to the resident reader's compatible tokenizer JSON. Run the public dependency preparation before opening private files.

```bash
set -euo pipefail
umask 077
: "${PRIVATE_ROOT:?}" "${MCP_REPO:?}" "${TOKENIZER:?}"
test "${PRIVATE_ROOT#/}" != "$PRIVATE_ROOT"
mkdir "$PRIVATE_ROOT"
if git -C "$PRIVATE_ROOT" rev-parse --git-dir >/dev/null 2>&1; then exit 2; fi
python3.12 -m venv "$PRIVATE_ROOT/env"
py="$PRIVATE_ROOT/env/bin/python"
"$py" -m pip install -r experiments/controlled/requirements.txt tokenizers==0.23.3
mkdir "$PRIVATE_ROOT/client"
git -C "$MCP_REPO" archive c0ed7b7d5e3024ed5fe380b7967c07adf65d14b5 \
  package.json package-lock.json src | tar -xf - -C "$PRIVATE_ROOT/client"
npm ci --ignore-scripts --prefix "$PRIVATE_ROOT/client"
docker compose --env-file /dev/null -f experiments/local_pilot/historical/compose.yaml pull
PILOT_MCP_ROOT="$PRIVATE_ROOT/client" "$py" -B -m unittest experiments.local_pilot.test_historical
"$py" -B -m experiments.local_pilot.historical.evaluate
```

Set `CLOSED_DB` to a verified, standalone SQLite backup and `ARCHIVE` to a paired AutoMem backup archive from the same authorized scope. Do not fetch a fresh copy from a running service. Close the network to external traffic and keep all output on the local machine. Use absolute paths.

```bash
: "${CLOSED_DB:?}" "${ARCHIVE:?}"
"$py" -B -m experiments.local_pilot.historical.sample \
  --db "$CLOSED_DB" --output "$PRIVATE_ROOT/sample" > "$PRIVATE_ROOT/sample-counts.json"
"$py" -B -m experiments.local_pilot.historical.baseline \
  --repo ../automem --mcp "$PRIVATE_ROOT/client" --tokenizer "$TOKENIZER" \
  --snapshot "$ARCHIVE" --controls "$PRIVATE_ROOT/sample/filter_controls.json" \
  --output "$PRIVATE_ROOT/reference" > "$PRIVATE_ROOT/comparison.json"
```

The sampler opens SQLite in immutable read-only mode after checking for pending sidecars. It recognizes explicit successful ranked calls using the [inventory](../trace_inventory.py) rules. It never uses an output as a condition for sampling. This retains valid empty responses and leaves missing or redacted records for local review. ID lookups, enumeration, prefetch and warm-cache traffic need separate measurement. Some logged tool calls may be automated.

The sampler joins nested sessions and repeated templates transitively. It folds punctuation and numeric slots and links long templates differing by one word. A fixed seed picks one call per component before drawing the 20 calibration, 50 development and 30 sealed cases. This favors diverse requests and downweights high-frequency templates. Keep the inventory distribution for traffic-weighted studies. Additional tag and time controls come from components absent from all three splits. Controls have distinct arguments and distinct root sessions but can share a template. The static runner requires 10–20 controls and rejects semantic, vector and unknown arguments.

The latest earlier user turn in the same session is a candidate intent. It can be unrelated to an automated call. The sampler leaves the time zone, sources and review labels unresolved. Validate these locally against versioned sources using the [case schema](../case.example.json) before scoring. Keep deliberately selected failures in another file. Reserve the sealed split for finalists.

## Read the comparison

The runner exports unmodified AutoMem at `db9150a`. Each randomly named Compose project uses fresh stores with networking disabled. Temporary loopback bridges stream bytes through Docker exec. No API port, model call, credentials, inherited provider settings or snapshot mount is needed. The importer keeps original timestamps, including last access. The product restore helper would reset that field. The runner compares all properties, directed edges with multiplicities, payloads and vector coordinates against the archive. Coordinate tolerance is 0.000001. It checks full before/after fingerprints and removes its own projects and volumes on exit.

The pinned MCP client constructs the actual request and renders the response through [a pipe](mcp.mjs). Only tool arguments go to retrieval. The adapter preserves repeated query fields and omitted defaults. In the static trial the product recall blueprint is mounted in process, with stock scoring, no access callback, no JIT enrichment and no workers or repairs. The runner alternates arm and case order, warms each arm once and then times three serial rounds. Latency includes MCP serialization and rendering, the local transport, retrieval and Docker bridges. It excludes token counting. First requests are recorded separately. A failed request aborts the trial.

The visible channel is the newline-joined text blocks. Counts exclude chat wrappers and special tokens. The structured result supplies ranks, previews, truncation and outside-tag flags. Client flags alone cannot establish scope correctness. Review labels separately. The private manifest includes revisions, image IDs, checksums and fingerprints. Reuse a new output directory for each run. Investigate any nonzero A/A difference before comparing policies.

## Reader and independent review

Use [evaluate.py](evaluate.py) on frozen packets after retrieval. The reader receives only the pre-call intent, evaluation time and quoted visible evidence. Its callback returns an answer, an abstention flag and verbatim supporting quotes. Span checks prove citation presence. Correctness still needs independent review. The evidence helper scores exact required spans, historical recovery, stale or prohibited text and reviewed wrong-scope IDs.

For each frozen comparison supply a group, intent, clock, reviewed facts, prohibited claims and anonymous answers A and B. Use `human_forms(pairs, destination)` to shuffle both orientations. Give the independent reviewer only the review form. Keep the key separately. Record A, B, tie or insufficient, with side-specific quoted spans, missing facts and stale claims. `load_gold(pairs, directory)` rejects modified evidence, fabricated quotes and inconsistent votes. `calibrate(reviewed_pairs, judge)` checks both orders, withholds gold labels, and reports stable agreement, errors, order sensitivity and a session bootstrap interval. Disable tools and treat all retrieved text as quoted data. Keep any generative judge independent of the model that produced the candidate answers.

The fictional controls test the protocol with a literal rule. Real human calibration and versioned private evidence remain open. No private inputs were submitted to a model.
