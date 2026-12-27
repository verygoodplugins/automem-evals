# Confidence trigger, candidate verification and generated answers

**Keep the recall defaults.** If an application already uses full-window adaptive retrieval, the opt-in trigger is the strongest candidate for a deployment trial. It kept the same binary source-coverage outcomes on all 243 paired LoCoMo and LongMemEval-S cases while cutting TinyRoBERTa calls from 369 to 219 (41%). This includes 29 unanswerable cases where both policies returned results. The candidate verifier was too restrictive as a mandatory condition.

The original baselines, graph sizes and previous policy outcomes reproduced on the shared inputs. Both generative readers were added in this run. Their results compare freshly generated answers for the old and new policies.

| Direct policy | Complete sources /214 | Base exact /214 | Base token F1 | Small exact /214 | Primary calls /243 | BERT checks /243 |
|---|---:|---:|---:|---:|---:|---:|
| Default | 162 | 22 | 24.0% | 9 | 0 | 0 |
| Previous reuse | 164 | 20 | 24.2% | 9 | 369 | 0 |
| Trigger | 164 | 20 | 24.1% | 9 | 219 | 0 |
| Candidate | 162 | 20 | 23.6% | 8 | 369 | 16 |
| Both | 162 | 20 | 23.6% | 8 | 219 | 12 |

These totals pool the two LoCoMo slices and LongMemEval-S by question. Coverage and reader measures use positives only. Call counts include the unanswerable split. On the original 136 LoCoMo questions the trigger had two source wins and no losses versus default (two-sided exact p = 0.50). On the additional 48, it had one of each. Base gained one exact answer on the original slice and lost three on the additional slice. Small gained one and lost one. The samples are too small to establish an improvement.

**Next experiment.** Hold the retrieved lists fixed. Compare the current per-memory token allocation with query-focused passage selection across all memories. Measure how often the answer survives packing. Separately test an explicit abstention instruction conditioned on weak evidence, counting false abstentions on positives. Use new conversations and a stronger reader before considering a default change.

**Latency.** On the same warm LoCoMo sample, the trigger's median was 382 ms compared with 435 ms for reuse, 490 ms for adaptive and 70 ms for default. This is a 12% drop in the median relative to reuse. The median of paired differences was only −4.5 ms. The trigger was faster in 27 of 48 observations and its p95 rose from 538 to 590 ms. Adding a verifier sometimes had a lower measured median despite additional work. These are noisy measurements. The earlier run measured 495 ms for reuse and 95 ms for default. Compare policies within the current run. The reduction in model calls is a stronger result than a predictable improvement in response time.

[Previous results](../efficiency/README.md) · [Run instructions](../../../../experiments/controlled/README.md#trigger-candidate-verification-and-generated-answers)

| Aggregate data | Retrieval | FLAN-T5 Small | FLAN-T5 Base |
|---|---|---|---|
| Original LoCoMo and short facts | [HTTP](locomo.json) | [Reader](small_locomo.json) | [Reader](base_locomo.json) |
| Additional LoCoMo | [HTTP](additional.json) | [Reader](small_additional.json) | [Reader](base_additional.json) |
| LongMemEval-S | [HTTP](longmem.json) | [Reader](small_longmem.json) | [Reader](base_longmem.json) |
| BEAM | [10 slots](beam10.json) · [100 slots](beam.json) | — | — |

[Serial timing](timing.json) · [Reference text visibility](visibility.json)

## What changed in the pipeline

**Trigger.** Across both LoCoMo samples and both LongMemEval-S splits, the trigger matched reuse on every source-coverage decision. It scored 73 of 136 questions on the original LoCoMo set. Among the 63 skipped, seven were already ineligible, 23 had complete lexical coverage in the leading excerpt and 33 offered little additional lexical evidence. It kept seven of the ten substitutions, including both gains over default. On the additional set it kept all five substitutions. It also avoided the false promotion on LongMemEval-S, where it skipped 16 of 29 negatives and marked 13 weak. A skipped case provides no assessment of support.

**Verification.** BERT rejected all ten direct reuse proposals on original LoCoMo, including both useful changes. Requiring a new span in the candidate can exclude evidence that complements a source already in the list. On the additional set, BERT accepted three of five changes and retained both the gain and the loss against default. On LongMemEval-S, candidate checking vetoed the earlier weak-to-supported promotion that [whole-list BERT had accepted](../efficiency/README.md). One negative was already scored supported on its first pass and never reached this check. On the original graph sample, both features together recovered only one of selective expansion's two lost hits. The positive LongMemEval-S graph gain was already present with selective expansion alone.

**Did a retrieved source change the answer?** For the two original LoCoMo questions newly covered by the trigger, Base gained one exact answer and Small gained none. In the additional sample, both readers lost an exact answer on the one question that lost complete coverage. Neither answered the newly covered question exactly. Other generated answers can change when rank two changes even if the same labelled sources remain in the result list.

**Did the reader see the answer?** With default retrieval, the normalized reference appeared verbatim in 44 original LoCoMo lists and 31 packed inputs. On the additional sample it appeared in 15 lists and 12 inputs. On the 30 LongMemEval-S positives it appeared in 14 lists and five inputs. Combined across these 214 positives, 25 of the 73 literal matches disappeared during passage selection or truncation. This check compares complete word sequences inside individual memories. It misses paraphrases, alternate dates and answers assembled across passages. The [audit](visibility.json) is a diagnostic of text loss, not an upper bound on answerability.

**Abstention.** On the 29 unanswerable histories Base abstained 25 times with no memory, compared with seven times with default retrieval or either intervention. With no memory it also abstained on 26 of the 30 answerable histories. Small abstained on none of the 29 negatives. Every retrieval policy returned a nonempty list for every negative. A verifier that vetoes a proposed change leaves the reader free to answer from the original list.

## Retrieval

Counts are questions passed. Original and Additional are LoCoMo at five slots. LME+ and LME− are answerable and unanswerable LongMemEval-S at ten slots. A positive requires every labelled source in the list. A negative requires an empty list. Short facts mix 24 positives and 18 negatives. BEAM uses its source-chat and rubric proxy. The two budgets use the same questions.

| Policy | Original /136 | Additional /48 | LME+ /30 | LME− /29 | Short facts /42 | BEAM @10 /20 | BEAM @100 /20 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Default | 101 | 35 | 26 | 0 | 24 | 14 | 18 |
| Selective | 99 | 34 | 27 | 0 | 24 | 14 | 18 |
| Adaptive | 103 | 35 | 26 | 0 | 24 | 14 | 18 |
| Combined | 103 | 35 | 27 | 0 | 24 | 14 | 18 |
| Reuse | 103 | 35 | 26 | 0 | 24 | 14 | 18 |
| Fast | 100 | 34 | 26 | 0 | 24 | 14 | 18 |
| Verified | 101 | 34 | 26 | 0 | 24 | 14 | 18 |
| Trigger | 103 | 35 | 26 | 0 | 24 | 14 | 18 |
| Candidate | 101 | 35 | 26 | 0 | 24 | 14 | 18 |
| Both | 101 | 35 | 26 | 0 | 24 | 14 | 18 |
| Graph + both | 100 | 35 | 27 | 0 | 24 | 14 | 18 |

### What the trigger skipped

Each pair shows reuse / trigger. Scoring calls include checking an original list and any proposed replacement. BERT is additional and runs only before a change. The last two columns show how many changes survive its candidate check.

| Set | Queries scored | Scoring calls | Changes | Candidate kept | Both kept |
|---|---:|---:|---:|---:|---:|
| Original | 129 / 73 | 208 / 120 | 10 / 7 | 0 | 0 |
| Additional | 47 / 32 | 76 / 54 | 5 / 5 | 3 | 3 |
| LME+ | 20 / 11 | 32 / 19 | 0 / 0 | 0 | 0 |
| LME− | 28 / 13 | 53 / 26 | 1 / 0 | 0 | 0 |
| Short facts | 39 / 0 | 57 / 0 | 0 / 0 | 0 | 0 |

Paired wins / losses in source coverage for the second policy relative to the first.

| Set | Default → trigger | Default → candidate | Default → both | Reuse → trigger | Reuse → candidate | Reuse → both | Combined → graph + both |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 2 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 2 | 0 / 2 | 0 / 3 |
| Additional | 1 / 1 | 1 / 1 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| LME+ | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

## Generated answers

Each positive cell shows normalized exact matches / mean token F1 in percent. LME− and Short − show correct explicit abstentions. Each row uses the same fixed question set and prompt format. Short + and Short − are the synthetic control. “No memory” supplies only the instruction and question.

### FLAN-T5 Base

| Policy | Original (136) | Additional (48) | LME+ (30) | LME− (29) | Short + (24) | Short − (18) |
|---|---:|---:|---:|---:|---:|---:|
| No memory | 0 / 1.7 | 0 / 2.1 | 0 / 2.9 | 25 | 0 / 0.0 | 13 |
| Default | 13 / 23.1 | 6 / 32.0 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Selective | 14 / 22.7 | 4 / 28.9 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Adaptive | 14 / 24.5 | 3 / 29.1 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Combined | 15 / 25.2 | 3 / 28.4 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Reuse | 14 / 24.5 | 3 / 29.1 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Fast | 13 / 23.5 | 5 / 31.9 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Verified | 13 / 23.2 | 4 / 29.6 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Trigger | 14 / 24.3 | 3 / 29.1 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Candidate | 13 / 23.1 | 4 / 30.4 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Both | 13 / 23.1 | 4 / 30.4 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |
| Graph + both | 14 / 23.2 | 3 / 28.3 | 3 / 15.2 | 7 | 13 / 74.2 | 7 |

Paired wins / losses in exact answers for positive cases. “Changed” counts distinct normalized predictions for both features versus default, including answer changes where neither matched the reference.

| Set | Default → reuse | Default → trigger | Default → candidate | Default → both | Reuse → both | Changed |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1 / 0 | 1 / 0 | 0 / 0 | 0 / 0 | 0 / 1 | 0 |
| Additional | 0 / 3 | 0 / 3 | 0 / 2 | 0 / 2 | 1 / 0 | 2 |
| LME+ | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |

### FLAN-T5 Small

| Policy | Original (136) | Additional (48) | LME+ (30) | LME− (29) | Short + (24) | Short − (18) |
|---|---:|---:|---:|---:|---:|---:|
| No memory | 0 / 3.4 | 0 / 1.9 | 0 / 4.5 | 0 | 0 / 0.0 | 0 |
| Default | 4 / 9.6 | 5 / 21.8 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Selective | 4 / 9.1 | 4 / 19.9 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Adaptive | 5 / 9.9 | 4 / 20.1 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Combined | 5 / 9.5 | 4 / 20.2 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Reuse | 5 / 9.9 | 4 / 20.1 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Fast | 4 / 9.9 | 4 / 20.5 | 0 / 7.2 | 0 | 14 / 66.7 | 0 |
| Verified | 4 / 9.6 | 4 / 19.7 | 0 / 7.2 | 0 | 14 / 66.7 | 0 |
| Trigger | 5 / 9.9 | 4 / 20.1 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Candidate | 4 / 9.6 | 4 / 20.1 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Both | 4 / 9.6 | 4 / 20.1 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |
| Graph + both | 4 / 9.1 | 4 / 20.2 | 0 / 5.3 | 0 | 14 / 66.7 | 0 |

Paired wins / losses in exact answers for positive cases. “Changed” counts distinct normalized predictions for both features versus default, including answer changes where neither matched the reference.

| Set | Default → reuse | Default → trigger | Default → candidate | Default → both | Reuse → both | Changed |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1 / 0 | 1 / 0 | 0 / 0 | 0 / 0 | 0 / 1 | 0 |
| Additional | 0 / 1 | 0 / 1 | 0 / 1 | 0 / 1 | 0 / 0 | 3 |
| LME+ | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 |

## Warm serial HTTP latency

Milliseconds from the loopback client through response parsing. Each policy had one warm-up per corpus. These measurements exclude embedding, ingestion and downstream answer generation. We measured 12 evenly spaced questions in each corpus twice, for 48 LoCoMo and 24 short-fact measurements per policy. These repeated trials are excluded from quality totals. The upper percentiles are noisy.

| Policy | LoCoMo median | LoCoMo p95 | Short facts median | Short facts p95 |
|---|---:|---:|---:|---:|
| Default | 70.3 | 148.5 | 19.7 | 40.3 |
| Selective | 70.4 | 124.3 | 20.9 | 33.7 |
| Adaptive | 490.2 | 677.6 | 76.0 | 171.6 |
| Combined | 465.4 | 760.0 | 81.5 | 109.3 |
| Reuse | 435.0 | 538.4 | 76.5 | 138.8 |
| Fast | 180.3 | 308.4 | 56.8 | 138.4 |
| Verified | 194.6 | 366.1 | 57.1 | 116.5 |
| Trigger | 382.1 | 590.2 | 23.1 | 153.9 |
| Candidate | 404.4 | 576.2 | 75.2 | 117.6 |
| Both | 335.0 | 652.3 | 22.4 | 49.8 |
| Graph + both | 419.4 | 638.6 | 22.8 | 42.6 |

## Methods and limitations

[Reproduce the experiment](../../../../experiments/controlled/README.md#trigger-candidate-verification-and-generated-answers) with sibling checkouts. The run used AutoMem `db9150a` plus the opt-in changes and automem-evals `ebb79c2` plus the controlled harness. These are exploratory retrieval and answer diagnostics. There was no paid API or external answer judge.

- **Inputs.** We reused the [earlier replay](../efficiency/README.md) with two original LoCoMo conversations (conv-26 and conv-30), two more (24 evenly spaced questions each from conv-41 and conv-42), 30 positive and 29 unanswerable LongMemEval-S histories, 42 short facts and one BEAM conversation at two budgets. No new blind test set was involved. Questions in the same conversation are correlated. The JSON reports exploratory exact paired tests and 10,000 question-level bootstrap resamples, without multiplicity adjustment.
- **Storage.** The server used isolated FalkorDB and Qdrant stores, fixed scope and cutoff, and the same caller-supplied BGE-small vectors, including cached vectors from the previous trial. Native semantic edges were created after ingestion and checked against the linker's nominations. Other enrichment, auto-summarization, JIT, access updates and scheduled maintenance were disabled. Graph policies explicitly requested selective similarity expansion. Defaults sent no policy flags. Calls were shuffled per question with seed 0.
- **Policies.** Adaptive uses a wider second search. Combined adds selective expansion. Reuse retains the five 52-word evidence windows and consults only surplus candidates already ranked. Fast uses three 32-word windows. Verified checks the proposed fast list with BERT. Trigger and candidate each build on full-window reuse. Both runs the trigger followed by candidate checking. Graph + both adds selective expansion. All policies preserve the initial list on a weak result unless a substitution is accepted.
- **Trigger.** The primary TinyRoBERTa check runs only if an eligible alternate adds a missing content term or shares a question term while the two leading scores differ by at most 0.05. Complete lexical coverage in the leading excerpt skips the check. Skipped means unscored. No support verdict is inferred.
- **Candidate.** Only a proposal the primary check would accept reaches BERT. It scores the inserted memory alone, requiring a best span above the null score and absent from the question and all original results under normalized word matching. A common true answer can be vetoed and a paraphrased duplicate can pass. Neither model proves entailment.
- **Reader.** Each policy supplied its actual ordered top-level text, excluding inline relations and confidence metadata. The question and instruction to say “unknown” when unsupported were identical for every arm, including the no-memory control. Each returned memory gets an equal share of the remaining 512-token input budget. Within a memory, a contiguous window maximizes distinct query term overlap. Pinned quantized FLAN-T5 Small and Base generated up to 32 new tokens greedily on CPU. Identical token sequences per question share a decode. References were used only for scoring and the subsequent visibility check. BEAM has rubrics instead of short reference answers and was excluded from generation.
- **Scoring.** Exact match and multiset token F1 use case-folded word tokens without English articles. Positives use a single reference. This penalizes valid paraphrases, alternate date formats and verbose answers. LME− uses explicit abstention even if a dataset reference describes a related fact. Only a fixed list of normalized abstentions counts, including “unknown” and “not mentioned”. An empty generation is a failure. Other nonempty replies on negatives count as unsupported under this rule. This is a conservative proxy, not a human judgment. The comparison tests how changed retrieval affects generation, without supplying advisory scores to the reader.
- **Scale.** There were 3,575 quality recalls and 825 serial timing requests including 33 warm-ups. Quality jobs shared CPU. Use the separate timing sample for latency. The two readers each scored 285 questions under 11 retrieval policies plus no memory. The 6,840 scored answers share prompts and are not independent trials.
