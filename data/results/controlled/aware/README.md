# Do speaker labels, session dates and draft verification improve AutoMem answers?

Exploratory reader experiment · 26 December 2026 · [Prior reader results](../packing/README.md)

**Keep the earlier evidence packer as the reference for future reader work. Leave AutoMem defaults unchanged.** On six new conversations the earlier packer improved FLAN-T5 Large token F1 in every conversation, from 35.49% overall with the original reader to 43.01%. Preserving speaker and time context raised exact matches from 23 to 24 out of 96 but reduced F1 to 42.03%. The draft verifier ranked many correct answers higher than errors, yet its automatic refusals cost too many correct answers.

## What changed on the held-out histories

- **Packing.** The new method changes passage selection and spends part of the budget on headers. Against prior packing, Large gained five exact answers and lost four. Three previously visible literal references disappeared, including two lost exact answers. Only one new reference became visible and it produced one new exact answer. Across conversations the F1 difference was −0.99 percentage points (95% interval −5.39 to +4.11). This experiment compares two complete packing methods and cannot attribute the change solely to the headers.
- **Time questions.** On the 18 temporal questions, Large F1 went from 21.18% with the original prompt to 25.13% with previous packing and 27.97% with the new method. Both packers earned two exact matches. Base moved the other way, from 14.6% to 10.4% F1 with the new method. The category is small. A future test could add compact headers only for time or speaker questions, holding the selected excerpts fixed.
- **Verification.** Both readers selected a zero cutoff. Every nonzero threshold in the calibration grid discarded at least one correct draft. At the separate fixed cutoff of 0.1 with the new packer, Large declined 34/48 adversarial probes instead of 10/48. It also declined 49/96 ordinary questions instead of 10/96 and lost six exact answers. Its alignment AUC of 0.745 suggests a possible ranking signal for competing drafts. A single-draft veto is too costly here.
- **Retrieval.** The earlier selective graph and adaptive combination covered 69/96 ordinary questions compared with 66/96 for default. With prior packing it reached 45.35% Large F1 versus 43.01% for default. Both got 23 exact answers. With the new packer those retrieval policies had nearly identical F1 and each got 24 exact answers. The variants altered the returned text and may require extra retrieval work.

**Stronger reader check.** With the earlier packer and default retrieval on held-out histories, Large scored 23 exact answers and 43.01% F1 versus Base at 15 and 30.22%. With the new packer Base fell to 13 exact answers and 27.3% F1. Base produced one empty answer on an ordinary question with previous packing, scored as a failure. The exact counts and relative F1 ordering for both readers persist after removing the repeated question.

**Recommendation.** Keep both additions opt-in. Test a compact date and speaker prefix on the same passages chosen by the previous packer. Evaluate the verifier as a way to choose among draft answers with citations and separate paraphrase checks. Reserve new histories for that comparison. These six conversations have now informed development.

## How much context reached the reader?

With default recall, we decoded each excerpt exactly as it entered the reader. A complete prefix means it began with a session date and a speaker label from the retrieved memories. The last two columns count questions with a literal reference anywhere and with a literal reference in such an excerpt, respectively. A matching prefix does not establish that the speaker supplied the answer.

| Packing | Excerpts | With prefix | All excerpts prefixed /96 | Visible /96 | Visible with prefix /96 |
|---|---:|---:|---:|---:|---:|
| Original reader | 480 | 303 | 18 | 23 | 13 |
| Prior packing | 910 | 171 | 0 | 32 | 9 |
| Speaker and time | 632 | 632 | 96 | 30 | 30 |

## Held-out reader evaluation

Every row uses fresh default HTTP recall. The 96 ordinary questions contribute exact match, mean token F1, false abstentions and literal reference visibility. For the 48 adversarial probes we report explicit abstentions and nonempty answers. The last three rows use a fixed threshold as a sensitivity check. The unqualified verification rows use the calibration rule described below.

### FLAN-T5 Large

Calibrated cutoff 0. Default recall included every labelled source for 66 of 96 and a literal reference string for 33.

| Reader policy | Exact /96 | F1 % | Visible /96 | False abstentions /96 | Abstentions /48 | Answers /48 |
|---|---:|---:|---:|---:|---:|---:|
| Original reader | 19 | 35.5 | 23 | 10 | 12 | 36 |
| Original + verify | 19 | 35.5 | 23 | 10 | 12 | 36 |
| Prior packing | 23 | 43.0 | 32 | 8 | 10 | 38 |
| Prior packing + warning | 23 | 43.1 | 32 | 8 | 12 | 36 |
| Prior packing + forced refusal | 20 | 35.1 | 32 | 30 | 24 | 24 |
| Prior packing + verify | 23 | 43.0 | 32 | 8 | 10 | 38 |
| Speaker and time | 24 | 42.0 | 30 | 10 | 10 | 38 |
| Speaker and time + verify | 24 | 42.0 | 30 | 10 | 10 | 38 |
| Original + 0.1 cutoff | 14 | 22.6 | 23 | 59 | 37 | 11 |
| Prior packing + 0.1 cutoff | 17 | 26.9 | 32 | 56 | 36 | 12 |
| Speaker and time + 0.1 cutoff | 18 | 28.1 | 30 | 49 | 34 | 14 |

Paired changes on the same questions. Exact and abstention columns show wins / losses. F1 changes and intervals are in percentage points.

| Comparison | Exact | Abstention | F1 change | 95% interval |
|---|---:|---:|---:|---:|
| Prior packing vs Original reader | 7 / 3 | 3 / 5 | 7.5 | 3.5 to 12.9 |
| Speaker and time vs Original reader | 8 / 3 | 3 / 5 | 6.5 | -1.4 to 16.7 |
| Original + verify vs Original reader | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Speaker and time + verify vs Original reader | 8 / 3 | 3 / 5 | 6.5 | -1.4 to 16.7 |
| Speaker and time vs Prior packing | 5 / 4 | 3 / 3 | -1.0 | -5.4 to 4.1 |
| Prior packing + verify vs Prior packing | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Speaker and time + verify vs Speaker and time | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Prior packing + warning vs Prior packing | 0 / 0 | 2 / 0 | 0.1 | 0.0 to 0.4 |
| Original + 0.1 cutoff vs Original reader | 0 / 5 | 25 / 0 | -12.9 | -20.7 to -7.0 |
| Prior packing + 0.1 cutoff vs Prior packing | 0 / 6 | 26 / 0 | -16.1 | -21.3 to -12.5 |
| Speaker and time + 0.1 cutoff vs Speaker and time | 0 / 6 | 24 / 0 | -13.9 | -23.0 to -6.9 |

By conversation, each cell shows exact matches / F1 percent / explicit abstentions on adversarial questions. Each conversation contributes 16 ordinary and eight adversarial questions.

| Conversation | Original reader | Prior packing | Speaker and time | Speaker and time + 0.1 cutoff |
|---|---:|---:|---:|---:|
| conv-43 | 3 / 29.2 / 3 | 6 / 49.2 / 1 | 7 / 59.1 / 1 | 5 / 43.5 / 6 |
| conv-44 | 4 / 39.8 / 3 | 4 / 43.6 / 3 | 4 / 42.5 / 2 | 3 / 29.4 / 6 |
| conv-47 | 2 / 29.2 / 1 | 2 / 31.4 / 0 | 2 / 27.4 / 0 | 2 / 21.5 / 6 |
| conv-48 | 5 / 43.7 / 1 | 6 / 53.5 / 1 | 6 / 53.5 / 2 | 3 / 18.8 / 5 |
| conv-49 | 2 / 36.4 / 1 | 2 / 42.4 / 3 | 3 / 41.3 / 2 | 3 / 30.1 / 4 |
| conv-50 | 3 / 34.5 / 3 | 3 / 37.9 / 2 | 2 / 28.3 / 3 | 2 / 25.5 / 7 |

### FLAN-T5 Base

Calibrated cutoff 0. Default recall included every labelled source for 66 of 96 and a literal reference string for 33.

| Reader policy | Exact /96 | F1 % | Visible /96 | False abstentions /96 | Abstentions /48 | Answers /48 |
|---|---:|---:|---:|---:|---:|---:|
| Original reader | 10 | 22.0 | 23 | 6 | 0 | 48 |
| Original + verify | 10 | 22.0 | 23 | 6 | 0 | 48 |
| Prior packing | 15 | 30.2 | 32 | 3 | 1 | 47 |
| Prior packing + warning | 15 | 30.1 | 32 | 4 | 1 | 47 |
| Prior packing + forced refusal | 12 | 23.4 | 32 | 28 | 17 | 31 |
| Prior packing + verify | 15 | 30.2 | 32 | 3 | 1 | 47 |
| Speaker and time | 13 | 27.3 | 30 | 4 | 0 | 48 |
| Speaker and time + verify | 13 | 27.3 | 30 | 4 | 0 | 48 |
| Original + 0.1 cutoff | 9 | 14.5 | 23 | 66 | 34 | 14 |
| Prior packing + 0.1 cutoff | 9 | 18.5 | 32 | 54 | 36 | 12 |
| Speaker and time + 0.1 cutoff | 12 | 22.1 | 30 | 53 | 30 | 18 |

Paired changes on the same questions. Exact and abstention columns show wins / losses. F1 changes and intervals are in percentage points.

| Comparison | Exact | Abstention | F1 change | 95% interval |
|---|---:|---:|---:|---:|
| Prior packing vs Original reader | 8 / 3 | 1 / 0 | 8.2 | -0.3 to 18.1 |
| Speaker and time vs Original reader | 6 / 3 | 0 / 0 | 5.3 | -3.4 to 14.0 |
| Original + verify vs Original reader | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Speaker and time + verify vs Original reader | 6 / 3 | 0 / 0 | 5.3 | -3.4 to 14.0 |
| Speaker and time vs Prior packing | 2 / 4 | 0 / 1 | -2.9 | -6.1 to 0.8 |
| Prior packing + verify vs Prior packing | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Speaker and time + verify vs Speaker and time | 0 / 0 | 0 / 0 | 0.0 | 0.0 to 0.0 |
| Prior packing + warning vs Prior packing | 0 / 0 | 0 / 0 | -0.1 | -1.7 to 1.6 |
| Original + 0.1 cutoff vs Original reader | 0 / 1 | 34 / 0 | -7.5 | -9.2 to -5.9 |
| Prior packing + 0.1 cutoff vs Prior packing | 0 / 6 | 35 / 0 | -11.8 | -20.1 to -5.3 |
| Speaker and time + 0.1 cutoff vs Speaker and time | 0 / 1 | 30 / 0 | -5.2 | -9.1 to -2.2 |

By conversation, each cell shows exact matches / F1 percent / explicit abstentions on adversarial questions. Each conversation contributes 16 ordinary and eight adversarial questions.

| Conversation | Original reader | Prior packing | Speaker and time | Speaker and time + 0.1 cutoff |
|---|---:|---:|---:|---:|
| conv-43 | 2 / 25.9 / 0 | 5 / 45.9 / 0 | 4 / 41.7 / 0 | 4 / 38.3 / 5 |
| conv-44 | 1 / 18.5 / 0 | 1 / 16.9 / 1 | 2 / 21.8 / 0 | 2 / 21.8 / 5 |
| conv-47 | 2 / 15.8 / 0 | 1 / 20.5 / 0 | 2 / 21.5 / 0 | 2 / 15.8 / 6 |
| conv-48 | 0 / 10.2 / 0 | 4 / 38.6 / 0 | 3 / 31.9 / 0 | 2 / 17.7 / 5 |
| conv-49 | 2 / 24.6 / 0 | 0 / 23.1 / 0 | 0 / 16.0 / 0 | 0 / 13.3 / 4 |
| conv-50 | 3 / 36.9 / 0 | 4 / 36.3 / 0 | 2 / 30.8 / 0 | 2 / 26.0 / 5 |

## Comparison across retrieval methods

Each cell shows exact matches / F1 percent / adversarial abstentions on the held-out set. The coverage column counts ordinary questions with all required sources present.

### FLAN-T5 Large

| Retrieval | Coverage /96 | Original reader | Prior packing | Speaker and time |
|---|---:|---:|---:|---:|
| Default | 66 | 19 / 35.5 / 12 | 23 / 43.0 / 10 | 24 / 42.0 / 10 |
| Trigger | 68 | 20 / 35.8 / 13 | 23 / 43.7 / 10 | 24 / 42.2 / 12 |
| Selective graph | 67 | 20 / 36.8 / 12 | 24 / 44.8 / 9 | 24 / 42.9 / 12 |
| Selective graph + adaptive | 69 | 20 / 37.5 / 13 | 23 / 45.3 / 9 | 24 / 42.2 / 13 |

### FLAN-T5 Base

| Retrieval | Coverage /96 | Original reader | Prior packing | Speaker and time |
|---|---:|---:|---:|---:|
| Default | 66 | 10 / 22.0 / 0 | 15 / 30.2 / 1 | 13 / 27.3 / 0 |
| Trigger | 68 | 10 / 22.5 / 0 | 15 / 30.6 / 1 | 13 / 27.8 / 0 |
| Selective graph | 67 | 11 / 24.2 / 1 | 16 / 32.1 / 1 | 13 / 28.8 / 1 |
| Selective graph + adaptive | 69 | 12 / 25.0 / 1 | 16 / 33.0 / 1 | 13 / 29.3 / 1 |

## Bridge to the prior benchmark

These 48 ordinary questions from conv-41 and conv-42 are shared with the additional LoCoMo sample in the [previous packing trial](../packing/README.md). Their ordered texts matched the earlier captures on all 48 questions for each of default, trigger and combined retrieval. This is development data. Each cell shows exact matches / F1 percent with default retrieval.

| Reader | Original reader | Prior packing | Prior packing + warning | Speaker and time |
|---|---:|---:|---:|---:|
| Previous Base | 6 / 32.0 | 6 / 33.5 | 6 / 33.4 | — |
| Base rerun | 6 / 32.0 | 6 / 33.5 | 6 / 33.4 | 8 / 37.7 |
| Large rerun | 10 / 37.6 | 9 / 42.2 | 10 / 42.9 | 10 / 40.6 |

## Verification diagnostics

The alignment score compares the draft with extractive spans. AUC measures how often an exact draft outscores an incorrect draft, counting ties as half a win. Only scored drafts enter this diagnostic. The last columns count correct answers removed and additional abstentions on ordinary and adversarial questions under the fixed 0.1 cutoff.

| Reader and packing | Correct / incorrect scored | AUC | Exact lost | Extra false abstentions | Extra adversarial abstentions |
|---|---:|---:|---:|---:|---:|
| Large · Original reader | 19 / 103 | 0.8109 | 5 | 49 | 25 |
| Large · Prior packing | 23 / 103 | 0.7611 | 6 | 48 | 26 |
| Large · Speaker and time | 24 / 100 | 0.745 | 6 | 39 | 24 |
| Base · Original reader | 10 / 128 | 0.8992 | 1 | 60 | 34 |
| Base · Prior packing | 15 / 124 | 0.743 | 6 | 51 | 35 |
| Base · Speaker and time | 13 / 127 | 0.8661 | 1 | 49 | 30 |

## Temporal questions

18 LoCoMo category 2 questions from the held-out conversations with default recall. Each cell shows exact matches / F1 percent. This is a small subgroup.

| Reader | Original reader | Prior packing | Speaker and time | Speaker and time + 0.1 cutoff |
|---|---:|---:|---:|---:|
| Large | 1 / 21.2 | 2 / 25.1 | 2 / 28.0 | 0 / 6.9 |
| Base | 0 / 9.6 | 1 / 14.6 | 0 / 10.4 | 0 / 3.2 |

## Duplicate sensitivity

Conv-48 repeats one question with the same label and source. Removing the second occurrence leaves 95 ordinary questions and the same 48 adversarial probes. Each cell shows exact matches / F1 percent.

| Reader | Original reader | Prior packing | Speaker and time | Speaker and time + 0.1 cutoff |
|---|---:|---:|---:|---:|
| Large | 19 / 35.9 | 23 / 43.5 | 24 / 42.5 | 18 / 28.4 |
| Base | 10 / 22.2 | 15 / 30.5 | 13 / 27.6 | 12 / 22.4 |

## Downstream latency

Median / p95 milliseconds, CPU, one question at a time after a warm-up. For each of six held-out conversations we used the first ordinary and first adversarial probe. Each packing method generated a fresh draft in shuffled order. Timers before and after the verifier share that draft. These measurements exclude store access and model loading. Twelve cases per reader give only a rough tail estimate.

| Policy | Large | Base |
|---|---:|---:|
| Speaker and time | 2037 / 2226 | 755 / 1002 |
| Speaker and time + verify | 2195 / 2359 | 945 / 1250 |
| Prior packing | 1820 / 2569 | 719 / 1151 |
| Prior packing + verify | 1909 / 2830 | 886 / 1240 |
| Original reader | 1816 / 2107 | 699 / 988 |
| Original + verify | 1982 / 2258 | 890 / 1276 |

For Large, the median paired change versus the original reader was +19 ms for prior packing, +220 ms for speaker and time packing, and +369 ms for speaker and time packing with verification. On drafts that received an actual score with the new packer, checking took a median 181 ms for Large (nine drafts) and 175 ms for Base (ten drafts). Explicit abstentions skip the BERT check. This small, balanced timing sample differs from the earlier timing set. Use within-run comparisons only.

## Methods and limits

[Run instructions](../../../../experiments/controlled/README.md#speaker-and-time-context-with-answer-verification) · [Retrieval](retrieval.json) · [Large](large.json) · [Base](base.json) · [Context audit](context.json) · [Timing](timing.json)

- **Data.** The pinned LoCoMo adapter groups dialogue into approximately 850-character memories with a session-date header. It excludes unresolved or visually dependent evidence for categories 1–4. We took 24 evenly spaced eligible ordinary questions from each of conv-41 and conv-42 for development, exactly the prior additional split. For independent evaluation we used 16 from each of conv-43, conv-44, conv-47, conv-48, conv-49 and conv-50. Each of the eight histories contributes a separate eight evenly spaced category 5 questions. Their misleading premises are a refusal stress test. We treat an explicit abstention as success and never use the adversarial answer as a reference. A well-reasoned correction may also be valid but receives no credit under this rule. These probes are different from the earlier LongMemEval-S unanswerable histories.
- **Independence.** No held-out normalized questions or indexed texts matched the two calibration histories or the prior original LoCoMo sample from conv-26 and conv-30. Policy development used prior examples and synthetic tests. New histories are independent of this experiment's calibration, though still from the same public dataset. Pretraining exposure is unknown. A duplicate sensitivity check is included above.
- **Live retrieval.** AutoMem `db9150a` plus local opt-in changes, automem-evals `ebb79c2` plus the controlled harness. Each history had an isolated scope, a fixed cutoff, the same BGE-small vectors, native semantic links, and a top-five limit. The benchmark used disposable Docker FalkorDB and Qdrant stores. With the controlled clock, background enrichment, JIT, access updates and automatic summaries disabled, the default arm sent no retrieval policy flags. Trigger added the earlier lexical gate on reuse. Selective graph requested selective similarity expansion. Combined added adaptive retrieval. The four HTTP calls per question ran in shuffled order on the same indexed memories.
- **Reader.** All variants use only the ordered top-level texts actually returned. We used checksum-verified quantized FLAN-T5 Large and Base with the same tokenizer, 512-token input budget, greedy decoding and 32 generated tokens at most. Identical token prompts within a question and reader share one generation. There is no external judge. The reference is available to the scorer only. AutoMem has no default generator. “Original reader” is the evaluation client's equal per-result allocation with a local overlap window.
- **Packing.** Previous packing gives distinctive query terms more weight and includes neighboring chunks. The new packer selects turn windows of up to 48 words, boosts a queried speaker, favors time cues on temporal queries and keeps the original speaker and session date when present. It can include short adjacent turns from the same source. Headers are charged to the budget. It trims a final window around a term, skips excerpts that cannot fit a header and word, and restores source order. The context audit checks for exact decoded date and speaker prefixes seen in the retrieved text. This measures formatting and reference visibility, not attribution correctness. A date marks the session, which can differ from the date of the event discussed.
- **Earlier interventions.** The previous TinyRoBERTa warning changes the instruction if all visible passages lack a supported span. The earlier forced refusal diagnostic replaces a draft with “unknown” for that same condition. Both rows use the previous packer.
- **Verification.** For a concrete answer, the independent BERT SQuAD2 model checks up to two decoded passages, preferring answer terms then question terms. It selects a 128-token window per passage, scores whole-word spans of up to 24 WordPieces and includes a null alternative. The signal is the maximum over passages of expected normalized token F1 with the proposed answer, using a softmax over summed start and end logits. A low score can reflect paraphrase or reasoning across passages. The best passage index is diagnostic. This is neither proof of entailment nor a probability of correctness. A missing score or an explicit abstention leaves the draft unchanged.
- **Calibration.** On the previous packer with default retrieval, separately per reader, choose among 0, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.2, 0.4, 0.6 and 0.8. Disallow losses of exact answers on development data, maximize adversarial abstention rate minus false abstention rate and break ties toward the lowest cutoff. Use this same cutoff for every packer and retrieval method on the held-out histories. Scores strictly below the cutoff trigger “unknown”. A cutoff of zero leaves every answer unchanged. We also evaluate a preselected 0.1 cutoff regardless of calibration. No test labels influence either policy.
- **Scoring.** We retain the previous case, punctuation and article normalization, multiset token F1, exact match and fixed list of abstentions. Empty responses fail. Literal visibility requires the reference within one decoded excerpt. Paraphrases and alternative date formats may be missed. Paired F1 intervals enumerate all 46,656 resamples of six whole conversations with replacement. Question-level exact McNemar p-values in the JSON are descriptive because questions within histories are correlated. Six histories and multiple comparisons warrant caution.
