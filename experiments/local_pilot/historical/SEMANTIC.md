# Static semantic replay

This trial checks the pinned product and MCP client on two isolated copies of a saved corpus. It uses every request in the development split. The serving path has no text generation. The original filter-only A/A and its archived vectors remain intact.

## Local finding

The paired run matched on every comparison of ranks, evidence, rendered text, bytes, token counts and vector-search activity. Both stores remained unchanged after the probes. Some successful calls were empty and some packets reached the client budget. A majority of sampled calls postdated the archived snapshot. Among archived structured packets, only the jointly empty responses reproduced exact rank lists. Many historical IDs were absent from the source snapshot. Keep the paired run as a stability check and use versioned evidence before attributing any historical difference to decay.

## Evidence boundary

The closed SQLite backup includes explicit ranked calls, some structured responses, some text-only responses and missing outputs. Other memory-related events include prefetches and cache activity. They do not form a complete access trail. Several paired snapshots help identify changes between observed dates. A snapshot cannot reveal intermediate edits, unseen associations, exact access times or why an ID disappeared. Interpret the static replay at the host's UTC clock. A later change may be present for an earlier call, and later calls may request memories outside the snapshot.

The inventory found no compatible cached query-vector arrays, and sparse per-record encoder hints cannot establish a collection-wide encoder revision, input mode or normalization. The separate proxy re-encodes both document and query text with `BAAI/bge-small-en-v1.5`, using the local CPU ONNX release `aa8f8b060edb00e03bfdd08813a2949946c8ba55`. Both sides pass one raw string at a time through the same FastEmbed method, without a prefix. Each vector must have 384 finite normalized coordinates. The document cache stores binary float32 vectors under a digest of the exact source text in a private, snapshot-specific SQLite file. The revision, model assets and dependencies are included in the cache identity. Query reuse stays in memory.

All document IDs, text, edges, metadata and vector payloads remain fixed across the arms. The existing graph includes associations inferred using the original vectors. No link regeneration, enrichment, repair, access updates or new summarization occurs. The product uses its stock scoring defaults. This is a fixed-graph repeatability check. Historical overlap measures how often IDs recur under these conditions. It cannot measure relevance, factual accuracy or the quality of either encoder.

## Reproduce

Follow the [private preparation and sample guide](README.md) first. Use the same trusted local environment, fresh private output directories and closed backups. No network downloads are part of this trial. Supply the pre-existing controlled BGE cache as `LOCAL_MODELS`. The inputs file is an owner-only JSON mapping of absolute paths. The optional snapshot index is an owner-only JSON array of approved offline archives in this dataset. Leave it out for the single-snapshot inventory.

```bash
set -euo pipefail
umask 077
: "${PRIVATE_ROOT:?}" "${ARCHIVE:?}" "${CLOSED_DB:?}" "${TOKENIZER:?}" "${LOCAL_MODELS:?}"
export PRIVATE_ROOT ARCHIVE CLOSED_DB TOKENIZER LOCAL_MODELS
py="$PRIVATE_ROOT/env/bin/python"
mkdir -m 700 "$PRIVATE_ROOT/semantic"
"$py" -B - <<'PY'
import os
from pathlib import Path
from experiments.local_pilot.historical.sample import save
root = Path(os.environ["PRIVATE_ROOT"]).resolve()
if any((p / ".git").exists() for p in (root, *root.parents)):
    raise SystemExit("use a private directory outside Git")
refs = dict(archive=os.environ["ARCHIVE"], db=os.environ["CLOSED_DB"],
            models=os.environ["LOCAL_MODELS"], tokenizer=os.environ["TOKENIZER"],
            mcp=root/"client", sample=root/"sample", manifest=root/"reference/manifest.json",
            bge_cache=root/"semantic/bge.sqlite")
if os.getenv("SNAPSHOT_INDEX"):
    refs["archives_index"] = os.environ["SNAPSHOT_INDEX"]
save(root/"semantic/inputs.json", {k: str(Path(v).absolute()) for k,v in refs.items()})
PY
input="$PRIVATE_ROOT/semantic/inputs.json"
PILOT_MCP_ROOT="$PRIVATE_ROOT/client" "$py" -B -m unittest \
  experiments.local_pilot.test_semantic experiments.local_pilot.test_historical
"$py" -B -m experiments.local_pilot.historical.coverage \
  --inputs "$input" --output "$PRIVATE_ROOT/semantic/coverage.json"
nice -n 10 "$py" -B -m experiments.local_pilot.historical.semantic_vectors \
  --inputs "$input" --cache "$PRIVATE_ROOT/semantic/bge.sqlite" --threads 5 \
  > "$PRIVATE_ROOT/semantic/encoding.log"
"$py" -B -m experiments.local_pilot.historical.semantic \
  --inputs "$input" --repo ../automem --output "$PRIVATE_ROOT/semantic/paired" \
  > "$PRIVATE_ROOT/semantic/run.log"
```

For multi-snapshot coverage export `SNAPSHOT_INDEX` before writing the locator and add `--all-snapshots` to the coverage command. Reuse an existing cache only within the same private dataset and authorization boundary. A failed encoding run resumes after the last committed hundred documents. Static comparison requires a complete cache and refuses unseen document text.

## Interpret the private results

The runner verifies fictional MCP requests first. It then verifies both restored stores against the transformed archive, runs A forward, B reverse, B forward and A reverse, and checks store fingerprints again. The real client performs serialization and rendering. The harness checks every transmitted parameter against the original arguments. It counts vector attempts and completions to detect fallback after an error. Query expansion can produce multiple vector searches per request. Warm latency covers the final two passes through MCP, the product and local Docker bridges. It excludes the external tokenizer and all preparation.

The private output includes a manifest with aggregate comparisons and a separate first-pass packet file for local evidence scoring. Keep both out of Git and hosted model context. Only after freezing the packets does the runner compare archived structured IDs by exact instant and canonical argument match. The [observational scorer](observed.py) adds root-session checks and can recover evidence from supported text layouts. Varying denominators between the two reports reflect different parsing requirements.
