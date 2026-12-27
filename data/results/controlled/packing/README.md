# What reaches the reader after AutoMem recall?

Exploratory comparison · 26 December 2026 · [Previous reader benchmark](../reader/README.md)

**Advance packing to an independent reader trial. Keep AutoMem defaults unchanged.** On fixed default recall results, choosing passages raised FLAN-T5 Base token F1 from 23.96% to 27.48% and Small from 11.74% to 13.32%. The exact-match gains were modest. Adding an evidence warning to packed context did not improve exact answers or net correct abstentions for either model.

We generated answers from the same five sets of ordered HTTP results used in the earlier benchmark. Both readers reproduced every prior aggregate baseline, including the no-memory control. This comparison isolates how the reader uses the returned text. For each reader we evaluated 214 public answerable questions, 29 unanswerable histories and 42 separate synthetic controls.

## Where packing helped and hurt

- **More answers survived the 512-token limit.** Of 73 retrieved literal references, the previous reader kept 48 (65.8%) and the new packer kept 59 (80.8%). Packing recovered 15 and displaced four. In a separate [budget audit](budget.json), we capped each question at its previous evidence spend. The new packer still kept 59 while spending 91,145 evidence tokens versus 94,217. The ordinary 512-token run spent 96,451. The audit measures visibility only. All generated-answer comparisons below use the ordinary limit.
- **Base picked up eight exact answers and lost six.** Seven wins came from the 15 recovered references. One loss came from the four displaced references. Of the 44 questions where both prompts showed the literal answer, Base gained one and lost four. Even a visible answer can become harder to extract when nearby context changes. The remaining loss had no literal match in either prompt.
- **The net improvements are uncertain.** Base gained 0.93 percentage points in exact match (95% paired bootstrap interval −2.34 to +4.21, McNemar p = 0.79). Small gained 1.40 points (−0.93 to +3.74, p = 0.45). One empty Small answer with packing scored as a failure. The selective graph and adaptive retrieval combination found three more complete source sets than default, but tied default on packed exact matches for both readers.

## When the reader should decline to answer

The warning helped Base on short synthetic negatives (7 → 13 correct abstentions out of 18). It did not transfer to LongMemEval-S (7 → 6 out of 29). With packing, the warning corrected one negative and broke another, leaving 8/29 correct. It also raised false abstentions on answerable questions from three to eight. Small never explicitly declined a public negative under either prompt.

The support model flagged 22/29 negatives and 63/214 answerable questions after packing. Forcing a refusal whenever it flagged weak evidence raised Base correct abstentions from 8 to 24 and false abstentions from 3 to 64. A missing extractable span is too common on answerable histories to justify this rule.

**Next experiment.** Test packing on previously unseen conversations with a stronger reader. Compare the same passages with and without surrounding speaker and date context, and track regressions where both prompts contain the answer. For abstention, check the proposed answer against cited passages and choose a threshold on separate calibration data. Measure false abstentions and unsupported answers together.

## Evidence that reached the reader

These are positive questions with unchanged default retrieval. A literal match requires the normalized answer string to occur within one memory or one decoded passage. Coverage requires every labelled source in the raw results. Neither measure establishes that the generated answer is correct. Both FLAN-T5 models share a tokenizer.

| Set | N | Source coverage | Literal in results | Previous prompt | New prompt | Previous mean tokens | New mean tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original LoCoMo | 136 | 101 | 44 | 31 | 35 | 484.4 | 488.8 |
| Additional LoCoMo | 48 | 35 | 15 | 12 | 14 | 484.6 | 483.6 |
| LongMemEval-S | 30 | 26 | 14 | 5 | 10 | 451.7 | 507.9 |
| Total | 214 | 162 | 73 | 48 | 59 | 479.9 | 490.3 |

## Answer quality with default retrieval

Exact, token F1 and false abstentions use the 214 public positives. The wins / losses compare exact matches with the previous reader on the same questions. Correct abstentions and unsupported responses use 29 negative LongMemEval-S histories. Forced veto is a diagnostic that skips generation on weak inputs.

### FLAN-T5 Base

| Policy | Exact /214 | F1 % | Wins / losses | False abstentions | Correct abstentions /29 | Unsupported /29 |
|---|---:|---:|---:|---:|---:|---:|
| No memory | 0 | 2.0 | — | 175 | 25 | 4 |
| Previous reader | 22 | 24.0 | — | 6 | 7 | 22 |
| Packing | 24 | 27.5 | 8 / 6 | 3 | 8 | 21 |
| Warning | 22 | 23.6 | 0 / 0 | 9 | 6 | 23 |
| Packing + warning | 24 | 27.1 | 8 / 6 | 8 | 8 | 21 |
| Forced veto | 19 | 20.5 | 0 / 3 | 73 | 25 | 4 |
| Packing + forced veto | 23 | 24.0 | 8 / 7 | 64 | 24 | 5 |

Breakdown by positive set, with exact matches / F1 percent. The last column shows correct abstentions on the synthetic negatives.

| Policy | Original (136) | Additional (48) | LongMemEval-S (30) | Short facts (24) | Short negatives (18) |
|---|---:|---:|---:|---:|---:|
| Previous reader | 13 / 23.1 | 6 / 32.0 | 3 / 15.2 | 13 / 74.2 | 7 |
| Packing | 14 / 26.6 | 6 / 33.5 | 4 / 22.1 | 13 / 74.2 | 7 |
| Warning | 13 / 22.3 | 6 / 32.2 | 3 / 15.8 | 14 / 78.3 | 13 |
| Packing + warning | 14 / 26.1 | 6 / 33.4 | 4 / 21.8 | 14 / 78.3 | 13 |
| Forced veto | 12 / 20.1 | 5 / 28.2 | 2 / 9.9 | 10 / 55.6 | 18 |
| Packing + forced veto | 13 / 23.0 | 6 / 30.4 | 4 / 18.4 | 10 / 55.6 | 18 |

### FLAN-T5 Small

| Policy | Exact /214 | F1 % | Wins / losses | False abstentions | Correct abstentions /29 | Unsupported /29 |
|---|---:|---:|---:|---:|---:|---:|
| No memory | 0 | 3.2 | — | 2 | 0 | 29 |
| Previous reader | 9 | 11.7 | — | 0 | 0 | 29 |
| Packing | 12 | 13.3 | 5 / 2 | 0 | 0 | 29 |
| Warning | 9 | 12.1 | 0 / 0 | 0 | 0 | 29 |
| Packing + warning | 12 | 14.0 | 5 / 2 | 0 | 0 | 29 |
| Forced veto | 7 | 9.4 | 0 / 2 | 72 | 25 | 4 |
| Packing + forced veto | 11 | 11.1 | 5 / 3 | 63 | 22 | 7 |

Breakdown by positive set, with exact matches / F1 percent. The last column shows correct abstentions on the synthetic negatives.

| Policy | Original (136) | Additional (48) | LongMemEval-S (30) | Short facts (24) | Short negatives (18) |
|---|---:|---:|---:|---:|---:|
| Previous reader | 4 / 9.6 | 5 / 21.8 | 0 / 5.3 | 14 / 66.7 | 0 |
| Packing | 7 / 10.0 | 4 / 22.3 | 1 / 14.1 | 14 / 66.7 | 0 |
| Warning | 4 / 9.9 | 5 / 22.3 | 0 / 5.7 | 13 / 65.3 | 0 |
| Packing + warning | 7 / 10.9 | 4 / 22.1 | 1 / 14.9 | 13 / 65.3 | 0 |
| Forced veto | 3 / 7.8 | 4 / 18.3 | 0 / 2.2 | 11 / 54.2 | 18 |
| Packing + forced veto | 6 / 7.7 | 4 / 20.8 | 1 / 11.0 | 11 / 54.2 | 18 |

## Comparison with previous retrieval policies

Each cell shows exact matches on 214 public positives / correct abstentions on 29 negatives. Source coverage counts are for the unmodified retrieved lists. The warning changes only the instruction, without changing the excerpts.

### FLAN-T5 Base

| Retrieval | Sources /214 | Previous reader | Packing | Warning | Packing + warning |
|---|---:|---:|---:|---:|---:|
| Default | 162 | 22 / 7 | 24 / 8 | 22 / 6 | 24 / 8 |
| Reuse | 164 | 20 / 7 | 23 / 8 | 20 / 6 | 23 / 8 |
| Trigger | 164 | 20 / 7 | 23 / 8 | 20 / 6 | 23 / 8 |
| Trigger + candidate | 162 | 20 / 7 | 23 / 8 | 20 / 6 | 23 / 8 |
| Selective graph + adaptive | 165 | 21 / 7 | 24 / 8 | 20 / 7 | 24 / 8 |

### FLAN-T5 Small

| Retrieval | Sources /214 | Previous reader | Packing | Warning | Packing + warning |
|---|---:|---:|---:|---:|---:|
| Default | 162 | 9 / 0 | 12 / 0 | 9 / 0 | 12 / 0 |
| Reuse | 164 | 9 / 0 | 11 / 0 | 9 / 0 | 11 / 0 |
| Trigger | 164 | 9 / 0 | 11 / 0 | 9 / 0 | 11 / 0 |
| Trigger + candidate | 162 | 8 / 0 | 11 / 0 | 8 / 0 | 11 / 0 |
| Selective graph + adaptive | 165 | 9 / 0 | 12 / 0 | 9 / 0 | 12 / 0 |

## Serial reader time

Median and p95 milliseconds on 24 fixed questions per reader. Timed from text packing to final answer, including the support check for warning policies. The sample mixed 12 original LoCoMo questions with six positive and six negative LongMemEval-S cases. No store lookup or model loading is included. Each policy received one warm-up per model and generated fresh answers in a shuffled order. The small sample and variable answer lengths make p95 particularly noisy.

| Policy | Base median | Base p95 | Small median | Small p95 |
|---|---:|---:|---:|---:|
| Previous reader | 786.3 | 1526.9 | 245.7 | 449.4 |
| Packing | 817.9 | 992.2 | 274.2 | 425.1 |
| Warning | 1000.9 | 1644.9 | 467.4 | 664.4 |
| Packing + warning | 991.4 | 1327.8 | 530.8 | 716.6 |

For each question we also subtracted the previous reader's time, then took the median of those differences. Packing alone changed Base time by −12 ms and Small by +13 ms. Base was faster on exactly 12 of 24 questions, so a speedup is uncertain. Warning alone added 221 ms for Base and 192 ms for Small. Combining both added 224 ms and 273 ms respectively. The support check runs even on questions that never get a warning.

## How to reproduce and interpret the comparison

[Run instructions](../../../../experiments/controlled/README.md#context-packing-and-reader-aware-abstention) · [Earlier reader experiment](../reader/README.md) · [Base results](base.json) · [Small results](small.json) · [Serial timing](timing.json)

- **Inputs.** This is a downstream replay of the actual ordered top-level text from the [previous HTTP runs](../reader/README.md), using AutoMem `db9150a` plus local opt-in changes and automem-evals `ebb79c2` plus the controlled harness. Default recall sent no policy flags. The previous benchmark reader allocated equal token quotas and chose a local overlap window per memory. That reader is an evaluation client. AutoMem does not ship a default answer generator. The store, graph and raw rankings were fixed. Generation and scoring ran locally. This replay made no new retrieval queries and used no external judge.
- **Samples.** Original LoCoMo comprises 136 questions from conv-26 and conv-30. Additional LoCoMo has 48 from conv-41 and conv-42. LongMemEval-S contributes 30 positives and 29 negatives. Short facts are a separate control with 24 positives and 18 negatives. Public totals weight each question equally. BEAM has rubrics instead of concise reference answers, so it remains a retrieval-only test in the earlier report. The samples were used in previous development and are not an independent test set.
- **Prior retrieval policies.** Reuse checks candidates from the first retrieval. Trigger adds a lexical condition before scoring. Trigger + candidate also requires novel evidence from the inserted memory. Selective graph + adaptive uses native similarity edges and one wider search. Each reader policy operates on the same returned list within each retrieval arm. We reran the old reader on all five lists and on empty context. The harness requires agreement with previous source counts, exact scores, F1, abstentions, unsupported and empty responses before producing aggregates.
- **Packing.** We split visible text at sentence and turn boundaries into chunks of up to 24 whitespace-delimited words. Each query term receives a weight based on how rarely it occurs across returned sources. Previously covered terms get half credit. A new source gets a 0.75 bonus. Select the highest scoring chunk, then its next and previous neighbor if they fit. Suppress duplicate chunks, clip the last anchor around a query match if needed and restore source and passage order. At most ten contiguous passages are emitted. The final token boundary can fall inside a word. No question labels, reference answers or original hidden text enter this policy.
- **Abstention.** The previous prefix already requested “unknown” for insufficient context. The new warning replaces it only if the pinned TinyRoBERTa model finds no answer span beating its null score in any decoded passage. It checks each independently and stops at the first positive. An incomplete check without positive evidence leaves the question unscored. The replacement reads “The evidence is weak. If the context does not clearly answer the question, say unknown. Context:” It takes 21 tokens in place of 22 and preserves all evidence. An auxiliary veto experiment forces “unknown” on the same weak cases to quantify the cost of a stricter policy.
- **Generation.** Each pinned, quantized FLAN-T5 model used its original 512-token input limit and greedy decoding of up to 32 tokens. We reused a decode only for identical prompts within a question and reader. Each of the 285 questions was scored under five retrieval policies and six reader policies per model, plus a no-memory control. The paired comparisons do not treat these as independent observations. Support checks are separate from recall and use only visible passages.
- **Scoring.** We retained the original exact match and multiset token F1, with case folding and removal of punctuation and English articles. Empty answers fail. On negatives, a fixed list of explicit abstentions earns credit and other nonempty outputs count as unsupported. These measures can miss valid paraphrases and verbose abstentions. Literal visibility likewise misses alternative dates, paraphrases and answers assembled across passages. The main default-retrieval comparisons include two-sided exact McNemar tests and 10,000 question-level bootstrap resamples. Small samples, correlated questions, and multiple comparisons limit inference. No production accuracy claim follows from these local readers.
