# Does adding context or choosing between drafts improve AutoMem answers?

Exploratory reader experiment · 27 December 2026 · [Prior graph and packing benchmark](../aware/README.md)

**Keep the prior evidence packer as the reference reader policy. Leave AutoMem defaults unchanged.** On 48 new LongMemEval-S questions, FLAN-T5 Large rose from 8 to 12 exact matches and from 24.41% to 36.65% token F1 with prior packing. Neither new feature improved Large exact match. The combined changes helped Base on two questions, both from histories where previously seen distractors were removed.

## Findings

- **Default and graph recall tied on the new questions.** Both returned the same ordered top ten on all 48. Each covered all labelled sources in 46 cases. The earlier graph setting uses selective similarity expansion and adaptive retrieval. It ran against actual native graph links, but this sample cannot establish an advantage from graph expansion. The reader comparisons are paired, not independent evidence from two retrieval methods.
- **Enrichment preserved visible literal answers.** It changed 24 of 48 prompts and kept 18 literal matches, compared with ten for the original reader. Large token F1 fell by 0.58 percentage points and false abstentions rose from nine to eleven. On Base, enrichment gained one exact answer on a single-session assistant question.
- **Reranking rarely intervened.** With prior packing, 20 Large draft pairs differed after normalization. Thirteen had two concrete candidates. The verifier switched one answer without changing its F1. With enriched evidence, it kept every Large incumbent. On Base it changed three enriched drafts, recovering one additional exact answer. Both exact gains on Base came from the single-session assistant category.
- **The Base gain needs replication.** With both features Base rose from 10/48 to 12/48 exact and from 31.48% to 34.17% F1. The 95% paired interval for the F1 difference was −1.61 to +8.00 percentage points. On the 24 intact histories, exact stayed at 8 and F1 fell from 43.76% to 41.95%. Combining intact and filtered examples should not obscure that split.
- **The alternate instruction was promising on old conversations only.** Under the previous LoCoMo graph and packer, using only the alternate draft yielded 27/96 exact and 48.28% F1 versus 23/96 and 45.35%. It gained five exact answers and lost one. Both candidates were concrete in all five potential wins. The verifier kept the incumbent every time. On the fresh set the alternate alone scored 12/48 and 35.25% Large F1, below the prior packer's 36.65%. It declined only 3/12 withholding probes compared with 7/12 for the prior prompt.

**Next test.** Retain the single-draft prior packer as a control. Compare a compact extractive prompt with the current instruction on new histories, measuring incorrect answers with withheld evidence as well as exact gains. Before spending a second decode on every request, test whether the verifier can reliably select the better answer on a separate set of disagreeing draft pairs. For retrieval, sample histories with enough relevant graph links to change the returned list. The 48 fresh positive histories had only 122 native similarity edges across 2,198 indexed sessions.

## Fresh LongMemEval-S histories

Each cell shows exact matches / mean token F1 percent for 48 answerable questions. Original uses equal quotas for retrieved memories. Prior packing uses our previous evidence packer. Enrichment adds selective cues to it. Reranking uses the previous packer with two drafts. Both applies the two changes together. Graph + adaptive means selective semantic graph expansion with adaptive retrieval.

| Reader and retrieval | Coverage /48 | Original | Prior packing | Enrichment | Reranking | Both |
|---|---:|---:|---:|---:|---:|---:|
| Large · Default | 46 | 8 / 24.41 | 12 / 36.65 | 12 / 36.08 | 12 / 36.65 | 12 / 36.08 |
| Large · Graph + adaptive | 46 | 8 / 24.41 | 12 / 36.65 | 12 / 36.08 | 12 / 36.65 | 12 / 36.08 |
| Base · Default | 46 | 6 / 20.93 | 10 / 31.48 | 11 / 32.08 | 10 / 31.48 | 12 / 34.17 |
| Base · Graph + adaptive | 46 | 6 / 20.93 | 10 / 31.48 | 11 / 32.08 | 10 / 31.48 | 12 / 34.17 |

### Intact and filtered histories

Each row has 24 questions. Intact histories retain all eligible sessions. The filtered histories omit only previously used distractors. Both groups exclude all sessions from the prior controlled LongMemEval-S samples. The groups have different question mixes.

**FLAN-T5 Large**

| Split and retrieval | Original | Prior packing | Enrichment | Reranking | Both |
|---|---:|---:|---:|---:|---:|
| Intact · Default | 5 / 27.20 | 7 / 44.13 | 7 / 43.67 | 7 / 44.13 | 7 / 43.67 |
| Intact · Graph + adaptive | 5 / 27.20 | 7 / 44.13 | 7 / 43.67 | 7 / 44.13 | 7 / 43.67 |
| Filtered · Default | 3 / 21.62 | 5 / 29.18 | 5 / 28.48 | 5 / 29.18 | 5 / 28.48 |
| Filtered · Graph + adaptive | 3 / 21.62 | 5 / 29.18 | 5 / 28.48 | 5 / 29.18 | 5 / 28.48 |

**FLAN-T5 Base**

| Split and retrieval | Original | Prior packing | Enrichment | Reranking | Both |
|---|---:|---:|---:|---:|---:|
| Intact · Default | 3 / 22.11 | 8 / 43.76 | 8 / 43.04 | 8 / 43.76 | 8 / 41.95 |
| Intact · Graph + adaptive | 3 / 22.11 | 8 / 43.76 | 8 / 43.04 | 8 / 43.76 | 8 / 41.95 |
| Filtered · Default | 3 / 19.75 | 2 / 19.20 | 3 / 21.11 | 2 / 19.20 | 4 / 26.39 |
| Filtered · Graph + adaptive | 3 / 19.75 | 2 / 19.20 | 3 / 21.11 | 2 / 19.20 | 4 / 26.39 |

### What changed relative to prior packing?

These FLAN-T5 Large comparisons use the same retrieved lists within each pair. The last column shows paired mean F1 changes in percentage points with descriptive 95% bootstrap intervals. The LoCoMo sample is a replay of earlier histories and is kept separate.

| Retrieval | Change | Exact wins / losses | F1 change [95% interval] |
|---|---:|---:|---:|
| Default | Enrichment | 0 / 0 | -0.58 [-1.74, 0.24] |
| Default | Reranking | 0 / 0 | 0.00 [0.00, 0.00] |
| Default | Both | 0 / 0 | -0.58 [-1.74, 0.24] |
| Graph + adaptive | Enrichment | 0 / 0 | -0.58 [-1.74, 0.24] |
| Graph + adaptive | Reranking | 0 / 0 | 0.00 [0.00, 0.00] |
| Graph + adaptive | Both | 0 / 0 | -0.58 [-1.74, 0.24] |
| LoCoMo graph | Enrichment | 0 / 1 | -1.40 [-4.23, 0.45] |
| LoCoMo graph | Reranking | 0 / 0 | 0.00 [0.00, 0.00] |
| LoCoMo graph | Both | 0 / 1 | -1.40 [-4.23, 0.45] |

### Breakdown by question type

FLAN-T5 Large under graph + adaptive retrieval. Each type contributes eight questions. Changed counts prompts that received a different token sequence under enrichment.

| Question type | Changed | Original | Prior packing | Enrichment | Reranking | Both |
|---|---:|---:|---:|---:|---:|---:|
| knowledge-update | 4 | 5 / 62.50 | 6 / 81.25 | 6 / 81.25 | 6 / 81.25 | 6 / 81.25 |
| multi-session | 5 | 1 / 12.50 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 | 0 / 0.00 |
| single-session-assistant | 5 | 0 / 4.17 | 3 / 56.73 | 3 / 56.73 | 3 / 56.73 | 3 / 56.73 |
| single-session-preference | 0 | 0 / 1.71 | 0 / 2.01 | 0 / 2.01 | 0 / 2.01 | 0 / 2.01 |
| single-session-user | 2 | 1 / 47.86 | 2 / 57.71 | 2 / 58.42 | 2 / 57.71 | 2 / 58.42 |
| temporal-reasoning | 8 | 1 / 17.71 | 1 / 22.22 | 1 / 18.06 | 1 / 22.22 | 1 / 18.06 |

## Testing the alternate prompt on its own

Each cell shows exact matches / F1 percent for the 48 fresh questions with graph + adaptive retrieval. The alternate prompt asks for the shortest answer. This comparison uses each candidate by itself, before the ranking decision.

| Reader | Prior packing | Alternate alone | Enrichment | Enriched alternate alone |
|---|---:|---:|---:|---:|
| Large | 12 / 36.65 | 12 / 35.25 | 12 / 36.08 | 11 / 34.22 |
| Base | 10 / 31.48 | 9 / 30.25 | 11 / 32.08 | 11 / 31.75 |

## Replaying the prior LoCoMo result

The FLAN-T5 Large reader regenerated answers to all 96 ordinary questions using the ordered lists saved from the [prior graph + adaptive comparison](../aware/README.md). The original reader and previous packer matched prior exact answers, F1, false abstentions, literal visibility and source coverage. No LoCoMo result is counted in the fresh sample.

| Reader policy | Exact /96 | F1 % | False abstentions |
|---|---:|---:|---:|
| Original | 20 | 37.45 | 7 |
| Prior packing | 23 | 45.35 | 8 |
| Enrichment | 22 | 43.95 | 8 |
| Reranking | 23 | 45.35 | 8 |
| Both | 22 | 43.95 | 8 |
| Alternate alone | 27 | 48.28 | 2 |
| Enriched alternate alone | 26 | 48.39 | 4 |

## What the interventions actually did

The first table counts prompts changed and literal reference strings that survived in at least one visible excerpt. Mean input tokens include the question and instruction. Both tokenizers are identical.

| Sample | Changed | Visible before | Visible after | Mean tokens before | Mean tokens after |
|---|---:|---:|---:|---:|---:|
| Default | 24 | 18 | 18 | 509.3 | 510 |
| Graph + adaptive | 24 | 18 | 18 | 509.3 | 510 |
| LoCoMo graph | 45 | 33 | 32 | 478.5 | 495.9 |

The second table counts pairs with distinct normalized drafts, pairs of distinct nonempty answers without an explicit abstention, and actual replacements. Alternate-only counts exact answers available only from the second draft, including cases the rule protects from replacement. The last column shows actual gains and losses from switching.

| Sample | Packing | Distinct | Eligible | Switched | Alternate-only | Exact wins / losses |
|---|---:|---:|---:|---:|---:|---:|
| Large · Default | prior | 20 | 13 | 1 | 2 | 0 / 0 |
| Large · Default | selective | 20 | 11 | 0 | 1 | 0 / 0 |
| Large · Graph + adaptive | prior | 20 | 13 | 1 | 2 | 0 / 0 |
| Large · Graph + adaptive | selective | 20 | 11 | 0 | 1 | 0 / 0 |
| Base · Default | prior | 27 | 18 | 0 | 1 | 0 / 0 |
| Base · Default | selective | 25 | 16 | 3 | 1 | 1 / 0 |
| Base · Graph + adaptive | prior | 27 | 18 | 0 | 1 | 0 / 0 |
| Base · Graph + adaptive | selective | 25 | 16 | 3 | 1 | 1 / 0 |
| LoCoMo Large graph | prior | 40 | 32 | 0 | 5 | 0 / 0 |
| LoCoMo Large graph | selective | 35 | 29 | 0 | 5 | 0 / 0 |

### Withheld evidence controls

We repeated 12 queries after removing all labelled source sessions before indexing. Counts are explicit abstentions, not an accuracy measure. Other sessions may still support a valid answer. Reranking preserves the incumbent whenever either draft is an abstention.

| Reader and retrieval | Original | Prior packing | Enrichment | Reranking | Both |
|---|---:|---:|---:|---:|---:|
| Large · Default | 10 | 7 | 7 | 7 | 7 |
| Large · Graph + adaptive | 10 | 7 | 7 | 7 | 7 |
| Base · Default | 2 | 8 | 8 | 8 | 8 |
| Base · Graph + adaptive | 2 | 8 | 8 | 8 | 8 |

## Warm reader time

Serial CPU measurements for FLAN-T5 Large using graph + adaptive results from twelve fresh histories. After one warm-up, we ran packing methods in shuffled order and recorded elapsed time after the first draft and after generating and ranking both drafts. Store access, capture and model loading are excluded. Paired changes use the previous single-draft packer for each query. The tail estimate is noisy.

| Policy | Median ms | p95 ms | Median paired change ms |
|---|---:|---:|---:|
| Original | 1483 | 1953 | -234 |
| Prior packing | 1741 | 2074 | 0 |
| Enrichment | 1837 | 2273 | 48 |
| Reranking | 3583 | 4565 | 1748 |
| Both | 3578 | 4169 | 1826 |

Prior packing took a median 1.74 seconds, rising to 3.58 seconds for two drafts with reranking. Enrichment changed six of the twelve prompts. The selection step itself had a median below 1 ms across all twelve queries because a matching or abstained pair skips BERT. This figure includes skipped checks and does not estimate the cost of a full verifier call. Each reranked request still generated a second draft.

## Methods and reproduction

[Run instructions](../../../../experiments/controlled/README.md#selective-context-enrichment-and-answer-reranking) · [Retrieval](retrieval.json) · [Large](large.json) · [Base](base.json) · [Previous sample](previous.json) · [Serial timing](timing.json)

- **Scope.** This is an exploratory evaluation client in automem-evals `ebb79c2` with local changes against AutoMem `db9150a` with the earlier opt-in policies. AutoMem returns memories. The original, prior and experimental readers run after recall. The original reader is the previous equal-quota overlap window client. The prior packer selects distinctive query terms, nearby text and diverse sources. No production default changed.
- **Fresh sample.** All ten LoCoMo histories had been used. We switched to the pinned LongMemEval-S file and excluded the earlier controlled trial's 30 ordinary questions and 29 unanswerable histories. The exclusion set contains the IDs and stripped role-prefixed text of all eligible sessions in those histories, including distractors. We screened for unique session IDs, restricted sessions to the query cutoff and required every labelled source to remain. Candidates with a previously used source were excluded. We prioritized histories with no overlap, then followed dataset order to reach eight questions in each of six types. The first 24 histories needed no removals. The next 24 lost 73 previously seen distractor sessions in total. The 48 histories contain 2,198 indexed sessions and 84 distinct labelled source IDs. The dataset reuses some distractors across new histories. Freshness refers to the previous controlled experiments, not model pretraining.
- **Controls.** For the first two selected questions of each type, we built another isolated history after removing every labelled source. Withholding uses the references only to construct this separate test, never to choose reader evidence. Other sessions could still answer a query. These are twelve repeated queries, excluded from the positive totals. For the LoCoMo check we replayed the prior combined top-five HTTP results on the 96 ordinary questions from conv-43, conv-44, conv-47, conv-48, conv-49 and conv-50. Sessions are not pooled across benchmarks.
- **Live retrieval.** The fresh run used disposable Docker FalkorDB and Qdrant stores with the controlled clock, fixed BGE-small embeddings, isolated tags, a per-question cutoff and a top-ten limit. The harness disables background enrichment and access updates and verifies native semantic links against the linker's nominations. It calls default recall without experimental policy flags, selective similarity expansion, and selective expansion with adaptive retrieval on the same memories in shuffled order. Selective alone is a retrieval control that validates the adaptive step. We generated answers for default and combined recall. Retrieved source keys index the same ISO timestamps submitted at ingestion. The reader receives only the ordered returned text and, for enrichment, source dates. Concurrent readers made HTTP timing unsuitable for a latency comparison.
- **Enrichment.** Selection and reading order are those of prior packing. The implementation retains source and chunk coordinates. Explicit temporal terms such as “when”, “first”, “before” and calendar units can add a missing session date. Attribution terms such as “who”, “said” or “mentioned” can restore a speaker label. The source's embedded session date takes precedence when present. Added cues use free space first. The policy may trim up to 10% of the evidence budget from low-priority passage ends, protecting topic matches and retaining all selected chunks. Ungated requests use the previous packer verbatim. Token-level trimming can cut a word. The session date may differ from the date of the event discussed.
- **Drafts.** Pinned quantized FLAN-T5 Large and Base use the same tokenizer, 512-token input limit and greedy decoding up to 32 tokens. We preserve the earlier question and instruction for the first answer. A second 22-token instruction requests the shortest extractive answer and “unknown” when unsupported. Only the instruction changes. Neither draft is given a reference. Identical prompts within a question and reader share one deterministic decode. The timing trial generates fresh drafts.
- **Reranking.** The frozen rule keeps the incumbent on empty, equivalent or explicitly abstained drafts, and when either score is unavailable. The [previous BERT verifier](../aware/README.md) scores each answer against the same visible passages, checking up to two passages per answer. It estimates expected normalized token F1 with an extractive answer span including the null alternative. The challenger must score at least 0.50 and exceed the incumbent by at least 0.20. No threshold was tuned on the new histories. This method cannot repair an incumbent's false abstention or independently decide to refuse an answer.
- **Scoring.** We kept normalized exact match, mean multiset token F1 and a fixed abstention list. Empty generations fail. These metrics miss equivalent phrasing, alternate date formats and some reasonable preference answers. No remote model or judge was used. Paired F1 intervals use 5,000 deterministic bootstrap resamples of histories for LongMemEval-S and whole conversations for LoCoMo. Exact-match McNemar tests in the JSON are descriptive. The sample is small, comparisons are numerous and sessions may be correlated. The cross-benchmark comparison is about whether effects recur, not a direct change in absolute scores.
