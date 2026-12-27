# Single-search adaptive recall and independent verification

**Keep the defaults.** For experiments that already pay for adaptive recall, try `evidence_check=reuse`. It preserved the previous adaptive hit or miss on all 243 paired LoCoMo and LongMemEval-S questions while eliminating 147 wider searches. That reduced direct executions from 390 to 243. It also inherited the previous false promotion on an unanswerable history.

- **Speed.** On the warm serial LoCoMo sample, reuse reduced median HTTP time by 12% from 563 to 495 ms. Default took 95 ms. Reuse was faster than adaptive in 31 of 48 matched observations. The median of the paired differences was −26 ms. The two policy medians summarize different distributions. The [older shared-machine result](../tracks/README.md) was 475 ms for adaptive and 88 ms for default, so use the new side-by-side measurements for changes in speed.
- **Evidence.** Reuse gained two hits over default on the 136-question replay (95% bootstrap interval for the difference 0 to +3.68 percentage points, exact p = 0.50). It tied default on the 48 additional questions, with one gain and one loss. Shortening the windows cut median time by 60% versus adaptive, but lost four hits against it across the two sets. The paired controls implicate the shorter evidence view in those regressions.
- **Verification.** BERT rejected both earlier direct gains and let through the earlier unsupported promotion. It also vetoed one bad fast replacement on the original LoCoMo set. Keep verification advisory. The next comparison should test whether the proposed memory itself supplies missing evidence, and measure answer correctness on new conversations. A cheaper trigger before the first full model pass could address the remaining overhead.

[Original comparison](../tracks/README.md) · [Reproduction](../../../../experiments/controlled/README.md#single-search-adaptive-retrieval-and-independent-verification)

**Aggregate results** — [LoCoMo and short facts](locomo.json) · [Additional LoCoMo](additional.json) · [LongMemEval-S](longmem.json) · [BEAM @100](beam.json) · [BEAM @10](beam10.json) · [Wider-retry audit](audit.json) · [Reuse on LoCoMo](reuse.json) · [Reuse on additional LoCoMo](reuse_extra.json) · [Reuse on LongMemEval-S](reuse_lme.json) · [Serial timing](timing.json)

## Reusing candidates with the original windows

We repeated the direct policies with the same questions and a fourth policy, reuse. It keeps five 52-word windows for scoring. Like fast, it never issues a second direct search. The runner requires the initial support status to match adaptive. The final column shows how often a hit appeared or disappeared when switching from adaptive to reuse.

| Set | N | Default | Adaptive | Reuse | Fast | Searches saved | Reuse adoptions | Wins / losses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo replay | 136 | 101 | 103 | 103 | 100 | 79 | 10 | 0 / 0 |
| LoCoMo additional | 48 | 35 | 35 | 35 | 34 | 29 | 5 | 0 / 0 |
| LongMemEval-S positives | 30 | 26 | 26 | 26 | 26 | 12 | 0 | 0 / 0 |
| LongMemEval-S negatives | 29 | 0 | 0 | 0 | 0 | 27 | 1 | 0 / 0 |

## What changed on individual questions

- **Reproduction.** The original five comparison policies reproduced their previous coverage, attempt counts, adoption counts, status counts and graph sizes across all shared sets. On the additional LoCoMo sample, the two older retry policies each gained one question and lost one compared with default.
- **Shorter windows.** Fast lost three original LoCoMo hits against adaptive, with no gains. The graph version lost four against combined. On the two additional conversations fast lost one against default and graph fast lost two. Selective expansion alone explains the one extra LongMemEval-S positive hit. Neither fast variant added another.
- **Checking changes.** On the original LoCoMo set, BERT vetoed five of eight fast changes, recovering one lost hit. In graph mode it blocked five of nine changes, recovering one hit and losing another. On the additional set it blocked two substitutions in each mode without fixing the regressions. On the unanswerable LongMemEval-S set it vetoed the single fast promotion in each mode. Three cases were already marked supported before the retry and never reached this check.
- **Scoring every list.** Both standalone scores preserved every ID in order. On LongMemEval-S, BERT flagged 22 of 29 negatives as weak while TinyRoBERTa flagged 27. One question was ineligible. BERT called six negatives supported, including five that TinyRoBERTa flagged as weak. On the 30 positive histories it reduced weak flags on fully covered lists from ten to seven, with ten questions unscored by both. On the original LoCoMo slice, BERT flagged 57 fully covered lists as weak versus 54 for TinyRoBERTa. These are unreliable abstention rules.
- **Limits.** All variants returned results for every LongMemEval-S negative. A weak warning leaves the list intact. At BEAM's 100-slot cap no policy attempted a retry. At ten slots, the six wider searches and six fast checks produced no accepted replacement.

### Would BERT have fixed the previous retry?

The [separate audit](audit.json) ran the earlier policies again and applied BERT offline to each accepted list. We kept each proposed substitution only if BERT also scored it above 0.5. We used the two splits where the previous policies actually adopted changes. This isolates verification from the shorter windows and candidate reuse.

| Policy on original LoCoMo | Starting hits | Hits after older retry | Changes accepted by BERT | Hits after BERT |
|---|---:|---:|---:|---:|
| Adaptive after default | 101 | 103 | 1 of 10 | 101 |
| Combined after selective | 99 | 103 | 2 of 11 | 100 |

BERT rejected both direct gains and three of the four graph gains. It also **approved** the single weak-to-supported change on the negative split for both previous policies. Vetoing the fast policy’s false promotion did not generalize to the older policy. Models scored whole lists, so a supported decision could come from a different memory.

## Retrieval quality

Counts are questions passed. All labelled sources must be present in five LoCoMo chunks or ten LongMemEval-S sessions. A negative requires an empty list. BEAM uses the repository retrieval proxy and the two limits share questions. The short facts mix 24 positives and 18 negatives.

| Set | N | Default | Selective | Advisory | Adaptive | Combined | Independent | Fast | Verified | Graph fast | Graph verified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo replay | 136 | 101 | 99 | 101 | 103 | 103 | 101 | 100 | 101 | 99 | 99 |
| LoCoMo additional | 48 | 35 | 34 | 35 | 35 | 35 | 35 | 34 | 34 | 33 | 33 |
| LongMemEval-S positives | 30 | 26 | 27 | 26 | 26 | 27 | 26 | 26 | 26 | 27 | 27 |
| LongMemEval-S negatives | 29 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| BEAM @100 | 20 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 |
| BEAM @10 | 20 | 14 | 14 | 14 | 14 | 14 | 14 | 14 | 14 | 14 | 14 |
| Short facts | 42 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 | 24 |

Changes in complete coverage below count wins / losses. Each column compares the second policy with the first on the same questions.

| Set | Default → fast | Adaptive → fast | Combined → graph fast | Fast → verified | Graph fast → graph verified | Default → graph verified |
|---|---:|---:|---:|---:|---:|---:|
| LoCoMo replay | 0 / 1 | 0 / 3 | 0 / 4 | 1 / 0 | 1 / 1 | 0 / 2 |
| LoCoMo additional | 0 / 1 | 0 / 1 | 0 / 2 | 0 / 0 | 0 / 0 | 0 / 2 |
| LongMemEval-S positives | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 |

## Verification and coverage

The two standalone models scored the same default list without changing it. “Covered” means every labelled source was returned. Unanswerable questions count as uncovered. The weak columns count flags, including false alarms when all labelled sources are present. Unscored questions do not count as weak or supported.

| Set and model | Covered weak | Covered supported | Uncovered weak | Uncovered supported | Unscored |
|---|---:|---:|---:|---:|---:|
| LoCoMo replay · advisory | 54 | 43 | 25 | 7 | 7 |
| LoCoMo replay · independent | 57 | 40 | 20 | 12 | 7 |
| LoCoMo additional · advisory | 20 | 15 | 9 | 3 | 1 |
| LoCoMo additional · independent | 15 | 20 | 10 | 2 | 1 |
| LongMemEval-S positives · advisory | 10 | 7 | 2 | 1 | 10 |
| LongMemEval-S positives · independent | 7 | 10 | 2 | 1 | 10 |
| LongMemEval-S negatives · advisory | 0 | 0 | 27 | 1 | 1 |
| LongMemEval-S negatives · independent | 0 | 0 | 22 | 6 | 1 |

## Cost of interventions

Adaptive and combined count wider searches / accepted changes. Fast counts checks of the ranked pool / accepted changes. The verified variants call BERT once per fast acceptance. Their columns show the number of changes retained.

| Set | Adaptive | Fast | Verified kept | Combined | Graph fast | Graph verified kept |
|---|---:|---:|---:|---:|---:|---:|
| LoCoMo replay | 79 / 10 | 74 / 8 | 3 | 85 / 11 | 74 / 9 | 4 |
| LoCoMo additional | 29 / 5 | 25 / 5 | 3 | 28 / 3 | 27 / 4 | 2 |
| LongMemEval-S positives | 12 / 0 | 11 / 1 | 1 | 11 / 0 | 11 / 1 | 1 |
| LongMemEval-S negatives | 27 / 1 | 25 / 1 | 0 | 27 / 1 | 25 / 1 | 0 |
| BEAM @100 | 0 / 0 | 0 / 0 | 0 | 0 / 0 | 0 / 0 | 0 |
| BEAM @10 | 6 / 0 | 6 / 0 | 0 | 6 / 0 | 6 / 0 | 0 |
| Short facts | 18 / 0 | 18 / 0 | 0 | 18 / 0 | 18 / 0 | 0 |

## Warm serial HTTP latency

Timings in milliseconds. Each model and corpus had a warm-up call per policy. The 12 evenly spaced questions in each corpus ran twice in shuffled policy order. The 48 LoCoMo and 24 short-fact measurements per policy are repeated observations. The repeated trials are excluded from quality totals and significance tests.

| Policy | LoCoMo median | LoCoMo p95 | Short facts median | Short facts p95 |
|---|---:|---:|---:|---:|
| Default | 95.4 | 192.8 | 31.2 | 65.8 |
| Selective | 90.4 | 157.2 | 35.5 | 59.6 |
| Advisory | 304.5 | 505.7 | 76.8 | 110.2 |
| Adaptive | 563.2 | 816.8 | 97.4 | 148.1 |
| Combined | 573.4 | 757.2 | 94.7 | 187.4 |
| Independent | 244.9 | 418.0 | 111.7 | 247.9 |
| Fast | 226.8 | 471.3 | 75.0 | 163.1 |
| Verified | 229.8 | 463.5 | 66.3 | 102.7 |
| Graph fast | 227.1 | 427.5 | 70.3 | 215.0 |
| Graph verified | 251.2 | 536.1 | 82.7 | 135.5 |
| Reuse | 494.6 | 741.3 | 92.4 | 132.1 |

## How to reproduce and interpret the comparison

Run [the efficiency script](../../../../experiments/controlled/README.md#single-search-adaptive-retrieval-and-independent-verification) with sibling checkouts. This exploratory replay used AutoMem `db9150a` plus the opt-in changes and automem-evals `ebb79c2` plus the controlled harness. There were no paid calls, generated answers or answer judges. These are source-retrieval diagnostics, separate from the official benchmarks.

- **Paired design.** The default request omitted all policy flags. Each policy shared an exact tag scope, cutoff, result budget, caller-supplied BGE-small-en-v1.5 vectors and an isolated FalkorDB and Qdrant corpus. Some vectors were cached by input text with the same pinned encoder. The harness ran AutoMem's native semantic linker after ingestion and verified reciprocal edges. Other enrichment, auto-summarization, JIT, access updates and scheduled maintenance were off. Only graph policies requested selective expansion with similarity edges.
- **Samples.** The ten policies ran on the [previous 257 questions](../tracks/README.md) plus 48 additional LoCoMo questions. The original slice used conv-26 and conv-30. We took 24 equally spaced eligible questions each from conv-41 and conv-42 in release order using the same evidence filters. Both BEAM budgets use one conversation. Across ten jobs there were 3,250 main quality requests, 972 candidate-reuse control requests, 660 wider-retry audit requests and 825 timing requests including 33 warm-ups.
- **Changes.** Advisory uses TinyRoBERTa on up to five 52-word windows. Adaptive retries weak lists once with a wider search. Combined adds selective expansion. Fast limits the primary check to three 32-word windows and reuses up to five already-ranked candidates outside the returned list. The separate reuse control keeps the original windows while removing only the wider search. It was added after observing fast regressions and is exploratory. Any replacement must preserve rank one and move the list from weak to supported. Verified applies BERT only to fast proposals that would otherwise be adopted. Independent only scores the initial default list.
- **Verifier.** BERT ranks passages by inverse-frequency query overlap across up to ten memories and reads up to three distinct passages separately. Both models use a score above 0.5 for support. Weights, architectures and passage selection differ. Both models learned the SQuAD2 task, so errors can correlate. A list can contain a plausible span in a different memory from the substitution. Neither model certifies that a new item is relevant, that multi-hop evidence is complete, or that a reader will answer correctly.
- **Uncertainty.** Calls were shuffled per question with seed 0. Each quality JSON includes paired wins, losses, exact two-sided McNemar tests and 10,000 question-level bootstrap resamples. Small samples and shared conversations limit generalization. The quality jobs ran concurrently, so use only the separate timing file for speed comparisons. It measures loopback HTTP through response parsing on this cloud CPU, excluding client-side embedding and ingestion. A small repeated sample gives a noisy p95. Measure on deployment hardware before setting a latency target.
