# Semantic graphs and adaptive retrieval

**Keep the defaults.** Combining selective expansion with a confidence-triggered retry gained two complete LoCoMo hits and one LongMemEval-S hit without losing a baseline success on either set. The gains were small and the extra work was substantial. Median LoCoMo latency went from 88 to 482 ms. A retry also promoted one unanswerable question from weak to supported.

[Main replay](native.json) · [BEAM at 100](beam.json) · [BEAM at 10](beam10.json) · [Density control](union.json) · [Reciprocal control](mutual.json)

- **LoCoMo.** Unrestricted native expansion lost ten cases. Selective lost two. Adaptive alone gained two. Combining the features recovered both selective losses and gained two over default, all in category 4. Against default the combined change was +1.47 percentage points, paired 95% bootstrap interval 0 to +3.68, exact p = 0.50.
- **LongMemEval-S.** Selective recovered one knowledge-update case using two returned neighbors across the 30 positive queries. Unrestricted got the same case with 21 neighbors. Combined gained +3.33 points against default, interval 0 to +10, p = 1.00. The corpus was sparse, with only 113 of 1,416 positive-set sessions incident to any edge.
- **BEAM.** The 100-slot request reached the configured recall cap, so there was no room for a wider search. At 10 slots, six retries found no acceptable alternative. Selective preserved the baseline at both budgets. The extra graph work alone did not improve this proxy.
- **Abstention.** Advisory flagged 27/29 unanswerable histories while preserving the original results. It also flagged 12/30 answerable histories, including ten with complete evidence. Adaptive accepted one replacement on an unanswerable history, raising the number incorrectly marked supported from one to two. Only the hard check cleared those lists, at a cost of 10 answerable LongMemEval-S hits and 54 LoCoMo hits.
- **Next test.** Compare a cheaper retry trigger and an independent verifier on new conversations. Check reader accuracy and unsupported answers along with source coverage, especially when the first list already contains all evidence. Use serial runs on deployment hardware for a performance decision.

The five saved runs contain 3,304 HTTP recall calls across 257 distinct questions. Repeated budgets and graph projections are controls. The 42-question smoke set also reproduced from clean checkouts with the handoff patches.

## Native graph replay

Counts are questions passed. Positive LoCoMo and LongMemEval-S cases require every labelled source in the result list. Negative LongMemEval-S cases require an empty list. BEAM uses its retrieval proxy. The synthetic control mixes 24 positives and 18 negatives. Compare within each row.

| Set | N | Default | Unrestricted | Selective | Advisory | Adaptive | Combined | Hard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo | 136 | 101 | 91 | 99 | 101 | 103 | 103 | 47 |
| LongMemEval-S answerable | 30 | 26 | 27 | 27 | 26 | 26 | 27 | 16 |
| LongMemEval-S unanswerable | 29 | 0 | 0 | 0 | 0 | 0 | 0 | 27 |
| BEAM @100 | 20 | 18 | 18 | 18 | 18 | 18 | 18 | 14 |
| BEAM @10 | 20 | 14 | 14 | 14 | 14 | 14 | 14 | 10 |
| Short-fact control | 42 | 24 | 24 | 24 | 24 | 24 | 24 | 36 |

## What changed

Edges count distinct undirected pairs. Neighbors are returned expansion results summed across all queries. Retry counts show searches attempted and list changes accepted.

| Set | Edges | Unrestricted neighbors | Selective neighbors | Adaptive attempts | Adaptive adoptions | Combined attempts | Combined adoptions |
|---|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo | 583 | 236 | 47 | 79 | 10 | 85 | 11 |
| LongMemEval-S answerable | 74 | 21 | 2 | 12 | 0 | 11 | 0 |
| LongMemEval-S unanswerable | 74 | 13 | 2 | 27 | 1 | 27 | 1 |
| BEAM @100 | 4547 | 275 | 6 | 0 | 0 | 0 | 0 |
| BEAM @10 | 4547 | 29 | 4 | 6 | 0 | 6 | 0 |
| Short-fact control | 0 | 0 | 0 | 18 | 0 | 18 | 0 |

## Median HTTP latency in milliseconds

| Set | Default | Unrestricted | Selective | Advisory | Adaptive | Combined | Hard |
|---|---:|---:|---:|---:|---:|---:|---:|
| LoCoMo | 88 | 98 | 91 | 282 | 475 | 482 | 272 |
| LongMemEval-S answerable | 225 | 219 | 215 | 421 | 405 | 522 | 406 |
| LongMemEval-S unanswerable | 206 | 228 | 214 | 415 | 770 | 819 | 401 |
| BEAM @100 | 507 | 532 | 536 | 630 | 566 | 582 | 480 |
| BEAM @10 | 161 | 219 | 155 | 310 | 217 | 316 | 280 |
| Short-fact control | 17 | 21 | 17 | 45 | 62 | 64 | 42 |

## What the confidence score means

Advisory returned the same IDs in the same order as the default. A weak signal is useful for prompting verification. It is unsafe to infer that a weak list has no supporting source.

The [confidence audit](union.json) collected four score bands in the denser graph replay with expansion off. Each cell gives the number with complete gold evidence divided by the number scored. For unanswerable cases the numerator is zero by definition. Upper bounds are exclusive except for 1.0.

| Confidence | LoCoMo | LongMemEval-S answerable | LongMemEval-S unanswerable |
|---|---:|---:|---:|
| 0 to 0.25 | 52/76 | 10/12 | 0/27 |
| 0.25 to 0.50 | 2/3 | — | — |
| 0.50 to 0.75 | 2/6 | 1/2 | — |
| 0.75 to 1 | 41/44 | 6/6 | 0/1 |
| Skipped, no score | 7 questions | 10 questions | 1 question |

The score compares the best extractive span with the model's no-answer prediction on an excerpt. For example, the lowest LoCoMo band had a mean score of 0.012, yet 68% contained every labelled source. On the 29 unanswerable histories the check flagged 27 as weak, skipped one and called one supported with a score of 0.9635. This is a diagnostic of ranking and source coverage. Calibrating the probability that a reader could answer would require separate answer labels and held-out conversations.

## Does graph density matter?

The extra comparisons derive edges from the same document embeddings, with no questions or target IDs. They use a lower cosine threshold (0.65) to probe density and store one weighted `RELATES_TO` edge per pair. [Union](union.json) keeps a pair if either text nominates the other among its five nearest neighbors. [Mutual](mutual.json) requires both nominations, limiting each node to five neighbors. Compare the two projections to each other. Their storage type, insertion order, threshold and directionality differ from the native graph.

| Projection | Pairs | Default | Unrestricted | Selective |
|---|---:|---:|---:|---:|
| LoCoMo union | 588 | 101/136 | 89/136 | 100/136 |
| LoCoMo mutual | 182 | 101/136 | 92/136 | 100/136 |
| LongMemEval-S answerable union | 1,631 | 26/30 | 26/30 | 26/30 |
| LongMemEval-S answerable mutual | 1,251 | 26/30 | 26/30 | 26/30 |

On both LoCoMo projections selective expansion gained one case and lost two against default. On both LongMemEval-S projections unrestricted expansion gained one case and lost one. Selective produced zero changes in complete coverage there. Pruning hubs improved unrestricted LoCoMo retrieval by three cases. Neither projection beats direct retrieval on these samples.

## Method and limitations

- [Reproduction commands](../../../../experiments/controlled/README.md#native-semantic-expansion-and-adaptive-retrieval) use AutoMem `db9150a` plus local opt-in changes and automem-evals `ebb79c2` plus the controlled harness. Each corpus had isolated FalkorDB and Qdrant storage. One loopback fixture invoked AutoMem's native semantic linker after ingestion and verified its reciprocal writes. Native pairs have cosine at least 0.8 with five neighbor nominations per document. Other enrichment, auto-summarization, JIT, access updates and scheduled maintenance were off.
- The default arm sends no policy flags. All arms share tags, exact scope, as-of cutoff, caller-supplied BGE-small-en-v1.5 vectors and result limit. Semantic comparisons explicitly enable `expand_similarity=true`. Unrestricted uses `expand_relations=true`. Selective also permits a top-two score gap up to 0.05 as a traversal trigger, keeps the strongest surviving direct hit and permits one expanded result. Combined uses selective and adaptive together.
- The confidence model is local TinyRoBERTa SQuAD2 with no paid calls. Advisory and adaptive read at most five excerpts and skip unsupported query shapes. Adaptive tries one wider direct search, ranks new candidates by missing query terms, and accepts a rank-two insertion only if the resulting list becomes supported. Hard uses `evidence_check=excerpt` and can clear all results.
- The [prior replay](../policies.md) defines the same two LoCoMo conversations, 30 positive and 29 eligible negative LongMemEval-S questions, and 42 short synthetic controls. BEAM uses one 100K conversation with 20 questions, the project's source-chat/rubric proxy and a separate abstention proxy. Its two limits reuse the same questions. These are exploratory retrieval results. There is no generated answer, judge or official score.
- Aggregate JSON includes per-category outcomes, paired wins and losses, exact McNemar tests, 10,000 question-level bootstrap samples, mean top-level content characters, and median and p95 HTTP time in milliseconds. Calls were shuffled per question with seed 0. Several suites shared this cloud machine, so timing includes contention, initial model load and inference, and excludes client-side embedding. Some vectors were precomputed with the same encoder. Compare latency serially on target hardware. Questions sharing conversations are correlated, and the same datasets informed earlier development.
