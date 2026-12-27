# Reproduce the local lifecycle trial

Run from the root of `automem-evals` using Python 3.12. [Measured results](../../data/results/SUMMARY-20261227-local-lifecycle.md) cover three different workloads. The numerical workload measures the clock and grouped writes. The product trial measures briefing retrieval and Qwen reading. The private control measures the repeatability of a static restore. Keep their timings separate.

## 1. Check the clock and cache offline

Use a fresh private directory outside Git. These commands exercise the synthetic clock without Docker, internet access or a model. The stock cross-check needs the pinned AutoMem object in a sibling Git checkout.

```bash
set -euo pipefail
umask 077
WORK=$(mktemp -d "$HOME/automem-pilot.XXXXXXXX")
python3.12 -B -m unittest discover -s experiments/local_pilot -p 'test_*.py'
python3.12 -B experiments/local_pilot/clock/check_stock.py ../automem
python3.12 -B -m experiments.local_pilot.inference.fixture
python3.12 -B -m experiments.local_pilot.campaign "$WORK/campaign"
```

Append `--short` to the campaign and store launcher for just 30 days. The campaign refuses to overwrite an existing cold trial. The first 30-day parity control includes one extra minute to exercise the first cluster. The measured trials use the exact horizon, including the bootstrap minute. A missing result on a required warm hit aborts the run.

For each horizon, inspect `cold.json`, `warm.json` and `changed.json` in the corresponding `30d-500` or `365d-5000` subdirectory. A single SQLite cache is shared across rates within that horizon. Requests use different job IDs, while equal model inputs reuse the complete result. Changing a permit creates one new result and repeating it retrieves that result. The annual generator is deliberately deterministic. The synthetic reader gets a query and a frozen list of quotes. A separate exact match checks the permit answer or abstention. There is no network inference, learned encoder or tokenizer in this workload.

## 2. Repeat against disposable databases

Use a local Docker daemon. Public images and packages can require downloads. Keep the checkout and campaign cache on the same host. Provide `AUTOMEM_REPO` if the sibling path differs. Use a single measurement stream when comparing host performance.

```bash
python3.12 -m venv "$WORK/env"
source "$WORK/env/bin/activate"
python -m pip install -r experiments/controlled/requirements.txt
bash experiments/local_pilot/run_campaign.sh "$WORK/campaign"
python -B -m experiments.local_pilot.campaign_report "$WORK/campaign" > "$WORK/observations.json"
```

The launcher exports the committed server at `db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb` into a fresh lab and uses the [digest-pinned images](../decay_batching/compose.yaml) with random loopback ports. A new graph and collection are used for each rate. The launcher removes its own project and volumes on exit.

[Store verification](store_shadow.py) mirrors event changes at every due job and the end. The pinned scorer reads real graph degrees and source properties. It computes scores independently of the clock. Each pass checks the selected IDs and every buffered score, commits in groups of up to 128, and checks Qdrant operation acknowledgements. Final readback covers graph relevance, directed edges, source IDs and vector payload relevance. Graph-only summaries have no vector. The synthetic graph and vector signatures, probe rankings, evidence, job and event counts must match the cold trial. Failure stops the run. Use a fresh project for a retry.

`stores.json` reports the elapsed time for all three serial policies after the databases start. It includes the parity preflight, client setup, event preparation, worker receipts, direct synthetic vectors, in-memory jobs and probes, grouped scoring and writes, readback and comparisons. Docker startup, imports before the timer, exports and teardown are excluded. The process CPU and resident high-water counters exclude the Docker VM. Timings for worker and reader callbacks nest inside the corresponding event timings. Store verification runs after each simulated job. Do not sum the nested counters.

The independent [decay lab](../decay_batching/README.md) includes failure injection and a single-pass comparison against the stock write path. These are separate trials.

## 3. Run fixed-encoder product controls

The lab export requires the pinned `automem` and `mcp-automem` commits. The default repository parent is the directory above this checkout. Set `AUTOMEM_REPOS` to an alternative containing both repositories if needed. The earlier product suite uses Node 24, npm, curl and free loopback ports 16387 and 16338. Reuse the virtual environment above. When only the AutoMem sibling exists, the following commands prepare the missing public client in the disposable workspace.

```bash
ln -s "$PWD/../automem" "$WORK/automem"
git clone --no-checkout https://github.com/verygoodplugins/mcp-automem "$WORK/mcp-automem"
export AUTOMEM_REPOS="$WORK"
```

Run the controls from the checkout root.

```bash
bash experiments/local_pilot/prepare_lab.sh lifecycle "$WORK/lab"
npm ci --ignore-scripts --no-audit --prefix "$WORK/lab/base/mcp-automem"
python -B experiments/controlled/cache_model.py "$WORK/lab/models"
PILOT_MCP_ROOT="$WORK/lab/base/mcp-automem" python -B -m unittest discover -s experiments/local_pilot
(cd "$WORK/lab" && bash run.sh)
bash experiments/local_pilot/run_briefing.sh "$WORK/lab"
bash experiments/local_pilot/run_briefing.sh "$WORK/lab" --audit
```

The independent [briefing probe](briefing.py) compares two newly ingested references with opposite request order and checks the four retention arms against the earlier results. It forces the pinned scheduler's decay operation at the selected age, with an explicit importance threshold and actual collection name. Prior score and access fields reset before each rate. Physical store fingerprints are compared before and after the probes within a trial. Logical labels, scores and visible text are compared across replicas because storage IDs are freshly assigned. `--audit` is a separate concentrated case with six similar sources to test summary provenance. Results remain in the lab.

## 4. Run the resident reader and judge controls

These opt-in commands send short, fictional prompts to the existing pinned local model. Use them only on the designated Mac. [Admission and limits](inference/README.md) describe the pressure, queue, model and stream checks. A busy service defers the work. There is no cloud fallback, alternate model or change to AutoHub. No model is in the running retrieval path.

```bash
nice -n 10 python -B -m experiments.local_pilot.briefing_reader "$WORK/lab"
bash experiments/local_pilot/run_briefing.sh "$WORK/lab" --generated
nice -n 10 python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --generated
nice -n 10 python -B -m experiments.local_pilot.judge_controls "$WORK/judge" > "$WORK/judge.json"
nice -n 10 python -B -m experiments.local_pilot.judge_controls "$WORK/judge" --indexed > "$WORK/indexed.json"
```

The first reader run freezes results for 60 requests, repeats them with new job IDs, and extracts from all 25 source briefings, regardless of retrieval. The generated arm only saves non-abstentions, prepending the project title from the source and linking each note to its source with `DERIVED_FROM`. It reruns the same 15 requests. All input packets, raw outputs and model revisions stay outside Git. After the initial runs, verify both passes without contacting any model service.

```bash
python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --cache-only
python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --generated --cache-only
python -B -m experiments.local_pilot.reader_review "$WORK/lab" "$WORK/review"
```

The [review generator](reader_review.py) creates two blinded forms outside Git. Each contains 20 pairs in both orders. The reader form compares unchanged and generated arms across all 15 probes and compares the handwritten and generated arms on the five current details. The other form contains the scripted judge controls. Reviewers receive only the respective `review.json`. Keep the keys separate. Evaluate correctness and support from each side's own visible text. Prefer a supported answer to a guess or abstention. Record a tie for equivalent correct answers and insufficient evidence if neither side supplies one. Follow the [independent review procedure](historical/README.md#reader-and-independent-review) with `reader_review.load_pairs(lab)` or `list(judge_controls.pairs())`. Leave disagreements unresolved until adjudication.

The judge sees 20 independently scripted comparisons in both orientations. It never sees the gold verdict. The first protocol requires copied quotes and a structured response. The second uses one indexed span per side with a short verdict and two assessments. Results include invalid, inconsistent and order-sensitive decisions. Only the scripted pairs are used for these judge trials. Review of Qwen's own answers uses independent source and reference checks. Human calibration is still required before trusting private preferences.

## 5. Selective expiry

After freezing the generated arm, follow [the selective trial](SELECTIVE.md#reproduce) for two additional policies and the cache-only reader repeat.

## 6. Private controls and chronological replay

Follow the [private runbook](historical/README.md) only on the authorized local machine, with separately prepared offline backups. Keep private datasets, references, review keys, logs and outputs outside this checkout and the CPU lab. Never repurpose the synthetic launcher or the model commands above for private traces. Preserve the sealed split. No hosted deployment, paid inference, product patch or production request is part of these runs.

The [historical benchmark](historical/REPLAY.md) includes two independent source histories. It uses the actual product recall route and MCP rendering with a fixed local encoder. Its reader only extracts text already present in the frozen visible channel.
