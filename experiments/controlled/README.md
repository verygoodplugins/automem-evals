# Controlled AutoMem experiments

Use [the lab preparation instructions](../local_pilot/README.md#reproduce-the-earlier-experiments) to create the pinned, patched AutoMem sibling in a disposable directory. Run the commands below from that copy of `experiments/controlled`. Keep both the production restore and its comparison baseline on separate, unpatched code.

These are local diagnostics against the real HTTP API. The [first run](../../data/results/controlled/README.md) records the inputs, findings and limits. The maintained benchmark flows still live in AutoMem.

## Selective context enrichment and answer reranking

[Results](../../data/results/controlled/rank/README.md) · [Capture](rank_capture.py) · [Enrichment](selective_context.py) · [Reranker](answer_rerank.py) · [Reader](rank_reader.py) · [Evaluation](rank_eval.py) · [Report](rank_report.py)

From this directory run `bash run_tracks.sh rank` with the sibling AutoMem checkout, Python 3.12, curl, Docker Compose v2 and free loopback ports 16387 and 16338. This creates disposable stores and downloads the pinned datasets, reader models and support models described below. It captures fresh LongMemEval-S results, recreates the previous LoCoMo capture, then runs the readers and a serial timing sample. The score check stops if the LoCoMo control differs from the previous report. Investigate changes in the underlying capture or model before comparing results.

To reuse saved captures, run `bash run_rank.sh /path/to/rank/workdir`. That directory needs the fresh `http.gz`, the earlier aware capture as `previous.gz`, `lme.json`, `locomo10.json`, the `base`, `large` and `verifier` model directories, and the original `venv` unless `PYTHON` is set. No running server is required for replay. Only share the aggregate retrieval, Large, Base, previous and timing JSON files. The temporary traces contain conversation text. The replay script runs serially. For parallel CPU evaluation, use `rank_eval.py --shards N --shard I` with a separate output per zero-based shard. Supply every receipt file for that model and dataset to `rank_report.py`.

To use the downstream policies on a single result list, supply only the ordered top-level memories returned by AutoMem. The timestamp should be the date of the source session. Omit dates when unavailable. Set `AUTOMEM_VERIFIER_MODEL_DIR` to the local BERT SQuAD2 model directory when reranking.

```python
from pathlib import Path
from local_reader import Reader
from rank_reader import answer

reader = Reader(Path(work) / "large", "large")
memories = [r["memory"] for r in response["results"]]
result = answer(reader, question, [m["content"] for m in memories],
                dates=[m.get("timestamp") for m in memories],
                packing="selective", rank=True)
```

By default the helper preserves the original single-draft reader. Use `packing="prior"` for the previous evidence packer or `packing="selective"` for compact date and speaker cues. The separate `rank=True` flag generates two answers from the same excerpts and selects one. It leaves the incumbent unchanged on abstention or inconclusive evidence. The returned `selected` is the zero-based draft index. None of these options alters `/recall` or stored memories.

## Speaker and time context with answer verification

[Comparison and decision](../../data/results/controlled/aware/README.md) · [Capture](aware_capture.py) · [Packer](aware_packing.py) · [Verifier](answer_verification.py) · [Reader](aware_reader.py) · [Scoring](aware_report.py)

From this directory, run `bash run_tracks.sh aware` with the sibling AutoMem checkout, Python 3.12, curl, Docker Compose v2 and free loopback ports 16387 and 16338. The command creates disposable stores, fetches LoCoMo and the pinned models, captures four retrieval policies from the AutoMem HTTP API, and runs generation and verification locally. Use `bash run_aware.sh /path/to/aware/workdir` to repeat generation from a complete capture without Docker. The script prints the temporary output directory. Keep model assets, captured text and individual receipts out of source control. Publish only the aggregate retrieval, Large, Base, context and timing JSON files.

The local readers are [FLAN-T5 Large](https://huggingface.co/google/flan-t5-large) and Base (Apache 2.0). The [Large ONNX conversion](https://huggingface.co/dmmagdal/flan-t5-large-onnx-js-quantized/tree/0be7ba1a4e2eb0bc218944cfac36fd405ed94eb6) uses the same tokenizer and 512-token input budget as Base. The smaller model and support model sources appear below. The helper validates digests before running any model. The Large model alone requires about 825 MB of downloads and several GB of RAM. The default script runs readers sequentially. For parallel CPU evaluation, use `aware_eval.py --shards N --shard I` with a separate output per zero-based shard and pass **all** calibration and test receipts to the respective arguments of `aware_report.py`. Sharding only changes which complete questions each worker processes.

For a single request, create a pinned reader, supply the ordered text from the recall response and choose a policy. Set `AUTOMEM_VERIFIER_MODEL_DIR` to the local BERT SQuAD2 directory if checking drafts. The gate is off when `threshold` is omitted.

```python
from pathlib import Path
from local_reader import Reader
from aware_reader import answer

reader = Reader(Path(work) / "large", "large")
texts = [row["memory"]["content"] for row in response["results"]]
result = answer(reader, question, texts, packing="aware", threshold=0.1)
```

Here 0.1 is an illustrative cutoff used for sensitivity analysis. For the primary comparison the report selects a separate threshold per reader using only the two calibration histories. With no options `answer` uses the original equal allocation. Use `packing="packing"` for the previous evidence packer, or `packing="aware"` to preserve the session date and speaker if present. A returned `passage_index` refers to the zero-based entry in `passages` that best aligned with the draft. It is not a guarantee of support. The result includes retrieved text, so handle it as sensitively as the original response.

## Context packing and reader-aware abstention

[Benchmark report](../../data/results/controlled/packing/README.md) · [Reader policy](reader_policy.py) · [Packing](context_packing.py) · [Support check](reader_abstention.py) · [Paired evaluation](packing_eval.py)

Run `bash run_tracks.sh packing` from this directory for a fresh capture followed by generation, or `bash run_packing.sh /path/to/previous/reader/workdir` to reuse a completed `run_tracks.sh reader` directory. The fresh run needs the same setup as the reader benchmark below. The replay uses the existing models, matching pinned public datasets and three gzip captures. No running server is required for this stage. Set `PYTHON` to override the prior virtual environment. Both commands write per-question metrics in a fresh temporary directory and print the path. Only publish the aggregate Base, Small, budget and timing reports. The scorer checks for missing or duplicate questions and any baseline drift against the earlier reader results. A different AutoMem revision may change the result lists, so investigate a mismatch before comparing policies.

For a single opt-in experiment with an existing reader and an HTTP recall response, provision the TinyRoBERTa files described below and set `AUTOMEM_EVIDENCE_MODEL_DIR` to their directory. Use the same ordered top-level texts as the benchmark.

```python
from reader_policy import answer

documents = [item["memory"]["content"] for item in response["results"]]
result = answer(reader, question, documents, packed=True, abstention="warn")
```

With the default arguments, `answer` retains the previous reader prompt and skips support scoring. `packed=True` selects query-relevant excerpts across results. `abstention="warn"` changes only the instruction for weak evidence. The `"veto"` diagnostic returns `unknown` without generation on weak inputs. Neither option changes AutoMem retrieval or the stored data. The support check uses the sibling checkout and the CPU model. Model errors stop the experiment.

[Aggregation](packing_report.py) matches the five retrieval sources on every question and checks the previous no-memory control. [The budget check](packing_budget.py) repeats the visibility measurement with every question limited to the exact number of evidence tokens originally used. [Timing](packing_timing.py) measures downstream processing serially, with fresh generation per policy. The script runs all comparisons at a fixed 512-token input budget. The model revisions, licenses and temporary capture format are described below.

## Trigger, candidate verification and generated answers

[Benchmark report](../../data/results/controlled/reader/README.md) · [Retrieval](reader_replay.py) · [Reader](local_reader.py) · [Scoring](reader_score.py) · [Visibility audit](reader_visibility.py)

From this directory, run `bash run_tracks.sh reader` with sibling checkouts, Python 3.12, curl, Docker Compose v2 and loopback ports 16387 and 16338 free. The script creates a temporary environment and isolated stores, fetches the pinned data and models, measures retrieval, times a warm sample separately and generates answers offline. It prints a temporary directory with thirteen aggregate JSON files. The temporary datasets and gzip traces contain public conversation text. Keep them out of source control. The API does not run either generative reader.

The downstream models are [Google FLAN-T5 Small](https://huggingface.co/google/flan-t5-small) and [Base](https://huggingface.co/google/flan-t5-base) under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0), quantized for ONNX by [Xenova](https://huggingface.co/Xenova/flan-t5-base). `local_reader.py` pins the revisions and verifies the tokenizer, encoder and merged decoder digests. The evidence models and their licenses appear below. No API credentials or remote answer judge are used.

To replay only one set with cached files, use the same manual setup as the efficiency experiment. Run in a new output directory. With the three FLAN-T5 files in `$work/base` use

```bash
python reader_replay.py --cache "$cache" --model "$work/qa" --verifier "$work/verifier" \
  --synthetic --locomo "$work/locomo.json" --trace "$work/locomo.gz" --output "$work/locomo-retrieval.json"
python reader_score.py --size base --model "$work/base" --kind locomo --dataset "$work/locomo.json" \
  --trace "$work/locomo.gz" --output "$work/base_locomo.json"
```

The `locomo` scoring group expects short facts followed by both original conversations. For the other groups choose `--additional` or `--longmem` alone in the replay and the corresponding `--kind` when scoring. The scorer validates the corpus and aligns reference answers by position. The reader receives only the question and ordered top-level text. Identical prompts per question share an answer across policies. The no-memory control uses the same instruction with an empty context. A separate `--timing 2` replay omits capture and generation. BEAM uses its rubric-based retrieval proxy only. After capture, the visibility audit counts normalized reference strings in the retrieved text and packed excerpts. It rechecks both readers on questions where the trigger changed complete source coverage against default.

## Single-search adaptive retrieval and independent verification

[Report and aggregate JSON](../../data/results/controlled/efficiency/README.md) · [Paired runner](efficiency.py)

Run `bash run_tracks.sh efficiency` from this directory with the same prerequisites as the native comparison below. The script runs ten jobs sequentially and prints their temporary output directory. It adds [deepset BERT base uncased SQuAD2](https://huggingface.co/deepset/bert-base-uncased-squad2) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), quantized by the [ONNX Community](https://huggingface.co/onnx-community/bert-base-uncased-squad2-ONNX). The API verifies both files before use.

To reuse the manual setup, start the isolated stores, fetch the TinyRoBERTa files described below and place the pinned public datasets in `$work`. For example, to repeat the timing comparison with no other jobs running, use

```bash
mkdir -p "$work/verifier"
bert=https://huggingface.co/onnx-community/bert-base-uncased-squad2-ONNX/resolve/f48ba2156677a06eed56b16137d9260419aca6a8
curl -fsSL "$bert/tokenizer.json" -o "$work/verifier/tokenizer.json"
curl -fsSL "$bert/onnx/model_quantized.onnx" -o "$work/verifier/model_quantized.onnx"
python efficiency.py --cache "$cache" --model "$work/qa" --verifier "$work/verifier" \
  --synthetic --locomo "$work/locomo.json" --timing 2 --output "$work/timing.json"
```

Add `--reuse` to a separate LoCoMo, additional or LongMemEval-S quality run to isolate candidate reuse with the original five full windows. This four-policy control repeats default, adaptive and fast alongside reuse. Timing mode includes all eleven policies.

To test verification independently of candidate reuse, pass `--audit --locomo "$work/locomo.json" --longmem "$work/lme.json"`. This rechecks the previous adaptive and combined adoptions using BERT on each actual returned list, outside the server. It covers the two sets with previous adoptions, LoCoMo and unanswerable LongMemEval-S. The replay measures the effect of accepting a change only if the independent score exceeds 0.5.

For quality, omit `--timing 2`. Use `--additional "$work/locomo.json"` on its own for 24 evenly spaced eligible probes from each of conv-41 and conv-42. The previous replay used conv-26 and conv-30. Use separate invocations with `--longmem "$work/lme.json"`, `--beam "$work/beam.parquet"` and the latter with `--beam-limit 10`. Supply a different output file each time. The runner checks order preservation for advisory modes, the original leading result for any substitution, one direct retrieval per new mode on single queries, and exactly one verifier check per proposal accepted by the corresponding fast policy.

## Native semantic expansion and adaptive retrieval

[Results, controls and interpretation](../../data/results/controlled/tracks/README.md) · [Paired runner](tracks.py) · [Automated setup](run_tracks.sh)

From this directory with sibling checkouts, Python 3.12, curl and Docker Compose v2, run `bash run_tracks.sh smoke` for the synthetic set or `bash run_tracks.sh full` for all comparisons. Run one command at a time with loopback ports 16387 and 16338 free. Each creates its own virtual environment, model directory and disposable Compose project and prints the output directory. The script downloads the models described below and fetches the public datasets for full and efficiency runs. Use the existing manual setup and pinned downloads below to reuse cached files.

```bash
common=(--cache "$cache" --model "$work/qa")
public=(--locomo "$work/locomo.json" --longmem "$work/lme.json")
python tracks.py "${common[@]}" "${public[@]}" --synthetic --output "$work/native.json"
python tracks.py "${common[@]}" --beam "$work/beam.parquet" --output "$work/beam.json"
python tracks.py "${common[@]}" --beam "$work/beam.parquet" --beam-limit 10 --output "$work/beam10.json"
python tracks.py "${common[@]}" "${public[@]}" --profile union --audit --output "$work/union.json"
python tracks.py "${common[@]}" "${public[@]}" --profile mutual --output "$work/mutual.json"
```

The native profile requires the sibling server's `app.link_semantic_neighbors` helper. In the isolated test launcher only, an authenticated loopback fixture runs that helper over the complete written corpus and verifies the stored reciprocal edges against its nominations. This avoids label leakage, write-order bias and unrelated background enrichment. No such route is installed in the distributed API. Retrieval and scoring operate through HTTP. The `union` and `mutual` profiles instead use `/associate` for corpus-only cosine projections. They stress graph density at 0.65. The audit reports binned confidence alongside complete source coverage.

## Local setup

Use Python 3.12 on Linux, Docker Compose and sibling checkouts named `automem-evals` and `automem`. The latter must include the evaluation clock change for the consolidation profiles. Run from this directory. The experiment requirements are separate from the stdlib runners.

```bash
python3.12 -m venv /tmp/automem-lab
source /tmp/automem-lab/bin/activate
pip install -r requirements.txt
work=$(mktemp -d)
cache="$work/models"
python cache_model.py "$cache"
python -m unittest discover
docker compose -p automem-controlled-lab up -d
trap 'docker compose -p automem-controlled-lab down -v' EXIT
curl -fsS http://127.0.0.1:16338/readyz
docker compose -p automem-controlled-lab exec -T graph redis-cli ping
python matrix.py --cache "$cache" --output "$work/matrix.json"
python holdout.py --cache "$cache" --output "$work/holdout.json"
python probes.py --cache "$cache" --output "$work/probes.json"
```

Use dedicated containers only. The launcher reserves 127.0.0.1 ports 16387 and 16338, assigns a new graph, vector collection, token and API port per profile, and rejects nonempty stores. It disables scheduled maintenance, sync, JIT, writes on recall and sibling dotenv loading. It explicitly supplies the same 384-dimensional BGE vectors to both retrieval paths. FastEmbed may truncate long input. Cold runs stop the background enrichment pipeline. Warm runs initialize local enrichment and wait for pending, queued and inflight work to clear. The optional spaCy package is absent from this environment. No external model credentials are passed. The score comparison uses the service's reported weight. Reject top-level and inline IDs outside the active manifest. Keep the aggregate output only.

Run teardown from this directory even after errors. Collection cleanup is per run. Graph data lives until container teardown. Do not mix these ports or the Compose project with any other service.

## Public data replays

Download only to scratch storage. All inputs are checksum verified. These commands exercise retrieval without an answer model. They do not consume a paid API budget.

```bash
hf=https://huggingface.co/datasets
curl -fsSL "$hf/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json" -o "$work/lme.json"
python longmemeval.py --dataset "$work/lme.json" --per-type 5 --cache "$cache" --output "$work/canary.json"

curl -fsSL "$hf/Mohammadta/BEAM/resolve/3205395e897e7318c7b094ef4e6047b9b82dbb03/data/100K-00000-of-00001.parquet" -o "$work/beam.parquet"
python beam.py --dataset "$work/beam.parquet" --conversations 1 --cache "$cache" --output "$work/beam.json"

dc="$hf/dc-bench-memory/dc-bench/resolve/52512929c51b722a80d0b452dd6af67c07d3f8c7"
curl -fsSL "$dc/dc_bench_pairs.jsonl" -o "$work/pairs.jsonl"
for domain in carousel deskflow gatefold northwind pocketflow railplan retaildesk tabletop; do
  curl -fsSL "$dc/$domain/${domain}_release_mem.jsonl" -o "$work/$domain.jsonl"
done
python dcbench.py --index "$work/pairs.jsonl" --histories "$work" --preflight --output "$work/preflight.json"
python dcbench.py --index "$work/pairs.jsonl" --histories "$work" --cache "$cache" --output "$work/dc.json"

git clone https://github.com/Cantaloupe-M/Mem2ActBench.git "$work/mem2act"
git -C "$work/mem2act" checkout --detach c935c65be9aa19c930b60657c0c4b2b7ea13a34a
python mem2act.py --root "$work/mem2act/Mem2ACTBench" --cache "$cache" --output "$work/mem2act.json"
docker compose -p automem-controlled-lab down -v
trap - EXIT
```

- **LongMemEval-S** selects the first five eligible non-abstention cases per type in release order. Remove sessions after the narrative cutoff and skip missing or ambiguous gold histories and duplicate session IDs. Index full eligible sessions without answer labels. C0 has no explicit edges. C1 adds sequential OCCURRED_BEFORE edges. C2 enables expansion. Raw ranks with cosine, and fused combines raw and C2 using RRF with constant 60. All retrieval arms have ten slots. Full history is an uncapped structural ceiling. Paired comparisons use the same cases and binary all-source coverage, with 10,000 bootstrap resamples and exact two-sided McNemar tests. This is a separate BGE retrieval trial from the [paid Memory Tax protocol](https://github.com/verygoodplugins/automem-evals/pull/79).
- **BEAM** uses one complete conversation by default, fixed timestamps, 100 slots, the repository's existing chunking and source-chat/rubric proxy. The nightly workflow reports the tested develop revision and aggregates in the job summary. It has no score threshold.
- **DC-Bench** uses the first fact-change pair per domain. Index only the action and page at each step. Delete and check both store counts before the next arm. The changed step index is used solely to score top-five inclusion. L1 and L2 stay null.
- **Mem2ActBench** includes every turn in the sessions referenced by a task. Select one eligible case per level by default. Literal source matches are diagnostics. Inferred labels may paraphrase their source. Optional `--reader-port PORT --model SNAPSHOT` uses an already running, offline OpenAI-compatible loopback reader for the five arms. Each prediction is scored as JSON with strict tool and argument matching. The code never executes predicted tools. The [Node pilot](https://github.com/verygoodplugins/automem-evals/pull/34) separately evaluates labelled facts.

## Selective expansion and evidence-aware abstention

[Results and limitations](../../data/results/controlled/policies.md) · [Paired runner](policies.py)

Use the local setup above with a sibling AutoMem checkout that implements both HTTP options. Run these commands before teardown, after downloading LongMemEval-S to `$work/lme.json`. All models run on CPU. The QA weights are the [ONNX Community quantization](https://huggingface.co/onnx-community/tinyroberta-squad2-ONNX) of [deepset TinyRoBERTa SQuAD2](https://huggingface.co/deepset/tinyroberta-squad2) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The server checks both file digests. The runner checks SHA-256 on both public datasets before ingesting them.

```bash
mkdir -p "$work/qa"
qa=https://huggingface.co/onnx-community/tinyroberta-squad2-ONNX/resolve/7c9f69b7e6228375169a4553bcfa6639152e3a69
curl -fsSL "$qa/tokenizer.json" -o "$work/qa/tokenizer.json"
curl -fsSL "$qa/onnx/model_quantized.onnx" -o "$work/qa/model_quantized.onnx"
curl -fsSL https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json -o "$work/locomo.json"
python policies.py --cache "$cache" --model "$work/qa" --locomo "$work/locomo.json" --longmem "$work/lme.json" --output "$work/policies.json"
python policies.py --cache "$cache" --model "$work/qa" --locomo "$work/locomo.json" --longmem "$work/lme.json" --excerpt --output "$work/excerpt.json"
python policies.py --cache "$cache" --model "$work/qa" --locomo "$work/locomo.json" --turns-only --output "$work/turns.json"
```

Omit both dataset flags for the 98 synthetic questions alone. Each corpus is written once, shared across the five arms, then deleted before the next corpus. The default arm sends no policy flags. All arms use the same query embedding, exact scope, as-of cutoff and result budget per question. Calls are interleaved with random seed 0. Unanswerable LongMemEval-S questions require an empty list even when the file includes related session IDs. The runner skips histories with duplicate IDs. It records only counts, paired statistics and local HTTP timing in milliseconds. Use a separate directory for each run.

## Interpreting profiles and receipts

`matrix.py` compares cold, enriched, one creative and clustering pass without decay (matured), decay plus those passes at weights 0 and 0.25, and the weighted profile plus forgetting. The evaluation clock uses a fixed as-of snapshot and cannot simulate continuous writes. Supersession is explicitly seeded. No automatic invalidation inference is assumed. The graph rerankers use known writer edges and a shared candidate pool of 20, capped to three results. Compare them to candidate-control. Server expansion and direct retrieval have a three-result request limit. Holdout candidates use 12 slots and a five-result final limit. The sweep filters the same saved candidates in memory. Scores do not select a shipping cutoff.

For already judged, private JSON receipts, `python analyze.py INPUT OUTPUT` accepts a JSON array, one record per question with a common frozen configuration identifier `block`, unique `id`, `type`, and boolean `raw`, `automem`, `fused` verdicts. For each raw-only win add at least two independent `repeats` with raw and automem verdicts. Supply a `trace` with boolean `write_drop`, `expanded`, `abstention_error` and session ID arrays `gold`, `current`, `history`, `expansion_off` from fresh probes. The analyzer reports stable losses, cause counts, fusion recovery and per-type Holm adjustments. See test_controlled.py for a minimal receipt. No model is called by the analyzer.
