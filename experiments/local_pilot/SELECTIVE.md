# Selective expiry for synthetic briefings

**Selective expiry recovered all five current details and supported all 15 reader answers.** The [earlier generated arm](../../data/results/SUMMARY-20261227-local-lifecycle.md) recovered four current details and supported 13 answers. Selective expiry kept three substantive briefings current. It matched the handwritten arm on reader support, while leaving three old briefing rows in 16 returned outcome slots. Keep product defaults unchanged until this tradeoff holds on independent cases.

## What was eligible

The writer supplied the weekday label, project title and transient action. [The policy](selective.py) checks that the original text starts with the complete expected header and task. It recognizes a limited set of imperative forms. The policy sees only this structured input, the source itself and the matching frozen Qwen extraction. It receives no question, later outcome, desired answer or list of people. The original source digest must match the extraction inventory. All decisions freeze before any retrieval experiment.

* **Transient only** expires a briefing at the next day's fixture anchor when the whole source is the expected transient task and extraction abstained. A conflict or any additional material keeps the original current. This expired 20 of 25 briefings.
* **Selective expiry** adds a second path. The whole remaining text must be one confirmed past-tense role assignment. The extraction must preserve the role, person and tense in the same or inverted word order. The note uses the project title and exact original clause. Two extractions qualified. Two changed the past tense to present and one abstained. Those three original briefings stayed current. No generated wording was added to the preserved clause.

The selective arm wrote each note at source availability, linked it to its original with `DERIVED_FROM`, and read back the edge, graph properties and vector payloads before setting `t_invalid` on the source. It checked the stored texts, vector dimensions and validity intervals again after the update and enrichment. A failed check aborts the disposable trial. These checks do not make a cross-store update atomic. The fixture retains every original for history. Only after ingesting all briefings and completing these writes did the experiment add the later outcomes.

## Evidence and reader support

The fixed BGE-small-en-v1.5 encoder, day-30 stock decay and zero relevance weight match the [pilot](RUN.md). Each policy saw five fictional projects and three questions per project. Retrieval counts are projects out of five. Each pair shows rank one followed by top five. History requires the original source ID. The old briefing column counts rows among the actual outcome results.

| Policy | Outcome @1 / @5 | Current detail @1 / @5 | History source @1 / @5 | Old briefing rows |
|---|---:|---:|---:|---:|
| Unchanged | 3 / 3 | 5 / 5 | 5 / 5 | 22 / 25 |
| Next-day expiry | 5 / 5 | 0 / 0 | 5 / 5 | 0 / 12 |
| Handwritten fact only | 3 / 3 | 5 / 5 | 1 / 5 | 17 / 25 |
| Handwritten fact and expiry | 3 / 5 | 5 / 5 | 1 / 5 | 0 / 15 |
| Generated fact and expiry | 3 / 5 | 4 / 4 | 2 / 5 | 0 / 15 |
| Transient only | 3 / 5 | 5 / 5 | 5 / 5 | 8 / 16 |
| Selective expiry | 3 / 5 | 5 / 5 | 3 / 5 | 3 / 16 |

The [reader](briefing_reader.py) saw only the question, current or history mode and up to five content strings. It used the original pinned Qwen4 build and settings. The scorer checked the frozen response against a reference term and required the entire normalized answer to occur contiguously in one visible passage. An extra unsupported word fails this test. This is a literal support check. It can miss valid paraphrases and cannot assess general entailment.

| Policy | Supported outcomes | Supported current details | Supported history | Total |
|---|---:|---:|---:|---:|
| Unchanged | 3 | 5 | 5 | 13 / 15 |
| Next-day expiry | 5 | 0 | 5 | 10 / 15 |
| Handwritten fact only | 3 | 5 | 5 | 13 / 15 |
| Handwritten fact and expiry | 5 | 5 | 5 | 15 / 15 |
| Generated fact and expiry | 5 | 3 | 5 | 13 / 15 |
| Transient only | 5 | 4 | 5 | 14 / 15 |
| Selective expiry | 5 | 5 | 5 | 15 / 15 |

Transient-only expiry returned the right detail at rank one in all five cases, yet one reader answer contained unsupported wording. Moving two facts to linked notes reduced old briefing rows from eight to three. It also pushed two historical source records below rank one. Neither selective policy improved outcome rank one over the unchanged baseline.

## Repeatability and cost

Three independent disposable Docker runs agreed on the decisions, retrieval ranks, metrics and 30 visible packets. Within each new arm, reversing request order reproduced all ranks, rounded scores and visible passages. Graph and vector fingerprints were unchanged by probes. The five earlier arms also reproduced their frozen reader answers and support counts using only the local cache.

The two new arms reused all 25 frozen source extractions. The initial reader pass used 20 new resident generations and 10 cache hits in 28.350 seconds, with 2,928 prompt and 107 completion tokens. A forced offline repeat reused all 30 outputs in 0.227 seconds. These times cover reader work only. Serving recall made no generative request. Paid spend was zero.

## Reproduce

Use the disposable lifecycle export and Python 3.12 environment from [RUN.md](RUN.md), sections 3 and 4, including the original reader and generated-arm controls. Keep the synthetic export, prompts, outputs, receipts and raw evidence outside Git. Run from the checkout root with `WORK` set to that private workspace. The first reader command needs the resident model during idle time. It generates only on a cache miss.

```bash
source "$WORK/env/bin/activate"
python -B -m unittest discover -s experiments/local_pilot -p 'test_selective.py'
bash experiments/local_pilot/run_briefing.sh "$WORK/lab" --selective
nice -n 10 python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --selective
```

With a frozen selective report, use only these repeat commands. Each launcher creates a fresh project. The selective run checks prior decisions, metrics and packets and preserves the first outputs.

```bash
bash experiments/local_pilot/run_briefing.sh "$WORK/lab" --selective
python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --selective --cache-only
python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --cache-only
python -B -m experiments.local_pilot.briefing_reader "$WORK/lab" --generated --cache-only
```

## Independent review

After freezing all three sets of reader outputs and completing the cache-only checks, create a fresh, private review directory.

```bash
python -B -m experiments.local_pilot.reader_review "$WORK/lab" "$WORK/selective-review" --selective
```

The [review generator](reader_review.py) compares selective expiry with unchanged, generated expiry and transient-only expiry on all 15 questions. It presents each of the 45 pairs twice in shuffled order with the sides reversed. Each answer travels with the exact passages the reader saw. The local run verified all 90 presentations against the frozen data and the separate order key. Keep the key and artifacts private. No human votes have been collected.

Use the [review instructions](RUN.md) with only `reader/review.json` visible to the reviewer. Validate completed votes with [load_gold](historical/evaluate.py) and `reader_review.load_pairs(lab, selective=True)`. Keep support for the answer separate from recovery of the original source ID. A quote in a derived note can support an answer even if the historical source itself was missing.

## Decision

Keep this rule confined to structured development fixtures. The five projects share one template, the reader and extractor share one model, and the grammar was informed by aggregate output shapes. The trial assumes a trusted transient field and immediate availability of the saved extraction. It does not establish safety for free-form notes, delayed jobs, summaries or concurrent edits.

Next, test held-out templates with multiple independent facts, corrections, negation, uncertain assignments, late arrivals and missing structured fields. Compare the simpler transient-only control against selective expiry on independently reviewed cases. Track unsupported reader answers, lost source evidence and obsolete tasks together. Keep uncertain material current and test expiry propagation through consolidation separately.
