# Gated ranking-flag default sweep

Date: 2026-11-13

Question: which off-by-default ranking flags in AutoMem should become defaults? Three candidates:

| flag | current default | tested "on" values |
|---|---|---|
| `RECALL_RELEVANCE_GATE` (#130, #186) | `0.0` | `0.15`, `0.40` (the two values the June relchain passes tried) |
| `RECALL_RECENCY_BIAS` (#158, #159) | `off` | `auto` |
| `VOYAGE_INPUT_TYPES` (PR #289, unmerged) | `off` | `query` |

Arms: `baseline` (all off), one arm per flag value, `all_on` (gate 0.15 + recency auto + voyage query),
and `baseline_repeat` as the drift floor.

This is an automem-evals A/B, not an official benchmark claim.

## Setup

Image: automem `develop` at `2a52c48` (includes the #283-#285 original-text search work) with the
PR #289 commit cherry-picked (`f492567` locally). One image, four stacks. Each arm force-recreates only
the API container with that arm's env, so stored data is identical across arms. Every arm switch was
verified inside the container (env values, plus the Voyage `query on recall only` log line present exactly
when `VOYAGE_INPUT_TYPES=query`).

| stack | data | enrichment |
|---|---|---|
| `sweep-v1` :8301 | `corpus_v1` snapshot + 8 associations, timestamps rebased (#104) | fully drained, JIT on |
| `sweep-v2` :8302 | `corpus_v2` snapshot, timestamps rebased | fully drained, JIT on |
| `sweep-beam` :8303 | BEAM 100K, 29,902 memories, **ingested with `time_anchor` timestamps** (as `beam_judged_eval.py` does) | frozen, JIT off |
| `sweep-locomo` :8304 / `sweep-locomo2` :8305 | LoCoMo10, 5,882 memories each | frozen, JIT off |

BEAM was ingested with timestamps so `recency_auto` has real chronology to work with. The retrieval
proxy's default untimestamped ingest gives every chunk roughly the same time.

LoCoMo ran judge-off with `OPENAI_API_KEY=""`, so categories 1-4 are scored by deterministic word
overlap against recalled memories. No LLM or OpenAI embedding calls. Absolute accuracy is therefore
below the published judged 84.74%; only same-stack deltas count. LoCoMo was split across two stacks
for time, each with its own baseline and repeat.

BEAM also ran a **keyword-bag rewrite** of all 400 questions (stopwords, question words and pronouns
stripped, e.g. "Have I worked with Flask routes and handled HTTP requests in this project?" →
"worked Flask routes handled HTTP requests project"). That mirrors how agents following the AutoMem
CLAUDE.md convention build Phase 2 queries from nouns.

## Results

### Drift floor

`baseline_repeat` moved no metric on BEAM or the corpora. Lists reordered: BEAM 6/400 (keyword 11/400),
session_start_v1 16/117, session_start_v2 3/182, graph_expansion_v1 10/39. LoCoMo is the exception:
identical runs flipped 2 questions on each stack (stack 1: 1 gained / 1 lost; stack 2: 2 gained), and the
same handful of temporal-arithmetic questions ("How many weeks passed between Maria adopting Coco and
Shadow?") flip between identical runs. Treat a LoCoMo arm with 3 or fewer flips as floor.

### BEAM 100K retrieval proxy (400 questions; source-chat MRR uses the runner's top-10 IDs)

Natural-language questions:

| arm | pass | proxy Δ (95% CI) | source MRR@10 Δ (95% CI) | hit@5 | better/worse | lists changed |
|---|---|---|---|---|---|---:|
| gate015 | 74.0% → 74.0% | +0.0000 | +0.0000 | 58.9% → 58.9% | 0/0 | 4 |
| gate040 | 74.0% → 74.0% | +0.0002 (−0.0045, +0.0052) | +0.0010 (+0.0001, +0.0024) | 58.9% → 59.2% | 5/1 | 60 |
| recency_auto | 74.0% → 74.0% | +0.0000 | **−0.0087 (−0.0181, −0.0013)** | 58.9% → 58.6% | 0/6 | 16 |
| voyage_query | 74.0% → 74.5% | +0.0038 (−0.0021, +0.0102) | +0.0047 (−0.0028, +0.0130) | 58.9% → 60.6% | 29/15 | 367 |
| all_on | 74.0% → 74.5% | +0.0037 (−0.0021, +0.0101) | −0.0028 (−0.0143, +0.0078) | 58.9% → 60.3% | 28/20 | 367 |

Keyword-bag rewrite of the same questions:

| arm | pass | proxy Δ (95% CI) | source MRR@10 Δ (95% CI) | hit@5 | better/worse | lists changed |
|---|---|---|---|---|---|---:|
| gate015 | 73.0% → 73.0% | +0.0000 | +0.0000 | 55.8% → 55.8% | 0/0 | 9 |
| gate040 | 73.0% → 73.0% | +0.0001 (+0.0000, +0.0003) | +0.0005 (+0.0000, +0.0013) | 55.8% → 55.8% | 3/0 | 22 |
| recency_auto | 73.0% → 73.0% | +0.0000 | −0.0082 (−0.0192, +0.0009) | 55.8% → 54.9% | 1/5 | 18 |
| voyage_query | 73.0% → 73.8% | +0.0045 (−0.0019, +0.0118) | **+0.0203 (+0.0088, +0.0324)** | 55.8% → 57.2% | 47/13 | 383 |
| all_on | 73.0% → 73.8% | +0.0045 (−0.0019, +0.0118) | +0.0139 (−0.0014, +0.0290) | 55.8% → 56.6% | 47/17 | 383 |

### Corpus suites (phases 2+3, 13 rulesets)

| arm | session_start_v1 nDCG@10 | session_start_v2 hits / nDCG@10 / P@5 | graph_expansion_v1 nDCG@10 |
|---|---|---|---|
| gate015 | 0.746 → 0.746 | 295 → 295 / 0.507 → 0.507 / 0.260 → 0.260 | 0.618 → 0.618 |
| gate040 | 0.746 → 0.746 | 295 → 295 / 0.507 → 0.509 / 0.260 → 0.260 | 0.618 → 0.618 |
| recency_auto | 0.746 → 0.746 | 295 → 295 / 0.507 → 0.507 / 0.260 → 0.260 | 0.618 → 0.618 |
| voyage_query | 0.746 → 0.736 | 295 → 289 / 0.507 → 0.506 / 0.260 → 0.264 | 0.618 → 0.619 |
| all_on | 0.746 → 0.736 | 295 → 289 / 0.507 → 0.506 / 0.260 → 0.264 | 0.618 → 0.619 |

The gate and recency flags are inert on the synthetic corpora (the gate reorders up to 73/182 v2 lists but
never across a relevance boundary; session-start queries have no temporal-intent words). Voyage `query`
repeats this morning's mixed pattern: per scenario, 2 better / 5 worse / 19 unchanged across the three suites.

### LoCoMo10 categories 1-4 (judge off, 1,542 questions)

Each arm is compared with the baseline on its own stack.

| stack | arm | accuracy | Δ pt (95% CI) | gained / lost | sign-test p | cat1 / cat2 temporal / cat3 / cat4 Δ pt |
|---|---|---|---|---|---|---|
| locomo | baseline_repeat | 78.12% → 78.12% | +0.00 (−0.19, +0.19) | 1 / 1 | 1.000 | −0.4 / +0.3 / +0.0 / +0.0 |
| locomo | gate015 | 78.12% → 78.05% | −0.06 (−0.19, +0.00) | 0 / 1 | 1.000 | +0.0 / +0.0 / +0.0 / −0.1 |
| locomo | gate040 | 78.12% → 78.57% | +0.45 (+0.13, +0.84) | 8 / 1 | 0.039 | −0.4 / +0.9 / +0.0 / +0.6 |
| locomo | all_on | 78.12% → 78.44% | +0.32 (−0.39, +1.04) | 17 / 12 | 0.458 | +0.0 / +0.6 / +1.0 / +0.2 |
| locomo-s2 | baseline_repeat | 78.31% → 78.44% | +0.13 (+0.00, +0.32) | 2 / 0 | 0.500 | +0.0 / +0.6 / +0.0 / +0.0 |
| locomo-s2 | voyage_query | 78.31% → 78.44% | +0.13 (−0.52, +0.78) | 15 / 13 | 0.851 | +0.0 / +0.3 / +1.0 / +0.0 |
| locomo-s2 | recency_auto | 78.31% → 78.18% | −0.13 (−0.32, +0.00) | 0 / 2 | 0.500 | +0.0 / −0.6 / +0.0 / +0.0 |

Judge-off LoCoMo marks a question correct when the answer's words show up in the recalled memories, and the
runner recalls 50-75 memories per question. That makes it a deep set metric: reordering inside the top 50 is
invisible to it. Small deltas are expected.

gate040's 8 / 1 (p = 0.039, not corrected for six arm comparisons) shrinks on inspection. Two of the gains
("Coco and Shadow", "Toby and Buddy") also flipped in the stack-2 no-change repeat. Four more are two questions
that LoCoMo10 lists twice ("What was Jolene doing with her partner in Rio de Janeiro?" and "Have Deborah and
Jolene been to Rio de Janeiro?"). Counting distinct questions that don't drift, it's 4 gained / 1 lost.

recency_auto's two losses: one ("After how many weeks did Tim reconnect with the fellow Harry Potter fan")
also flips between identical runs. The other is a real temporal comparison: "Which pet did Jolene adopt more
recently - Susie or Seraphim?" is correct at baseline and wrong with recency on. A comparison needs evidence
for both events, and a recency boost can push the older one out of the set. That mechanism is a guess. The
LoCoMo result JSON doesn't keep recalled IDs, so it wasn't traced.

voyage_query's 15 / 13 (+0.13 pt) matches the stack-2 repeat exactly. Voyage's BEAM gains are rank moves inside
the top 10, which this metric can't see.

## Findings

**`VOYAGE_INPUT_TYPES=query`: recommend as the new default (for Voyage users).** It is the only flag with a
gain whose CI clears zero: +0.020 source MRR@10 on keyword-style BEAM queries (47 better, 13 worse).
That is the opposite of the risk raised from the PR #289 PCI scenario. Keyword queries benefit more than
natural-language ones, which suits agents that recall with noun bags. Natural-language BEAM leans positive
(+0.005, CI spans 0); the synthetic session-start corpora lean slightly negative. It needs no re-embed and
reverts with one env var. LoCoMo shows no regression (15 gained / 13 lost, the same as the drift floor). The
formal gate PR #289 names is a judged LoCoMo run in the automem repo. This judge-off pass doesn't replace that,
but it found no reason to expect a problem.

**`RECALL_RECENCY_BIAS=auto`: do not flip; fix the trigger first.** It only fires on 16-18 of 400 BEAM
questions, and on those it hurts (source MRR −0.009, 0 better / 6 worse). The intent detector treats
descriptive "current"/"currently" as temporal intent: "What monthly amount did I say I'm currently paying for
my place on Bay Street?" fell from rank 1 to 4, and "...which one is currently faster" fell 1 → 5, while
the real knowledge-update question ("most recently") stayed at rank 1. LoCoMo agrees: 0 gained / 2 lost,
and the loss that isn't drift is a "which happened more recently" comparison. That's exactly the question type
recency bias exists to help. A fixed trigger also needs to leave two-event comparisons alone.

**`RECALL_RELEVANCE_GATE`: 0.40 is a candidate, not proven; 0.15 does nothing.** 0.15 is inert on every
suite. 0.40 is small and consistently positive, but no single suite proves it: BEAM +0.001 MRR (5 better /
1 worse), LoCoMo +0.45 pt (4 / 1 after removing duplicates and questions that drift, p = 0.38 alone), neutral
on the corpora. Pooled over BEAM and LoCoMo that's 9 better / 2 worse (sign test p = 0.065). The keyword slice
adds 3 / 0, but those are the same 400 questions reworded, so they don't count as independent. Low risk, small
upside: a defensible default if you want the gate on, but this run doesn't force it. The gate isn't a
filter. For results whose query evidence falls below the threshold, it scales importance, confidence, recency
and tag scores by `evidence / gate`. That reorders results, and anything it pushes below the limit drops out.
Tag-only recall (Phase 1, no query tokens) never enters the branch. Turning it on changes scores for everyone
who sends a query, so it needs a CHANGELOG line, not just a config default.

**`all_on` is worse than `voyage_query` alone** on natural-language BEAM, because recency's losses cancel
Voyage's gain. Flip flags one at a time, not as a bundle.

## Artifacts

- Corpus arm JSON/markdown: `data/results/flag-sweep-20261113/{session_start_v1,session_start_v2,graph_expansion_v1}-<arm>.*`
- LoCoMo arm JSON/logs: `data/results/flag-sweep-20261113/locomo{,-s2}-<arm>.*`
- BEAM runs: `data/results/beam-retrieval/sweep-<arm>{,-kw}/` (gitignored)
- Manifests: `data/seed_memories/corpus_v{1,2}-sweep.manifest.json` (gitignored)
