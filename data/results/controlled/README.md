# AutoMem controlled retrieval experiments

[Selective context enrichment and answer reranking](rank/README.md)

[Speaker and time context with answer verification](aware/README.md)

[Context packing and reader-aware abstention](packing/README.md)

[Confidence trigger, candidate verification and generated answers](reader/README.md)

[Single-search adaptive retrieval and independent verification](efficiency/README.md)

[Native semantic graphs, advisory confidence and adaptive retrieval](tracks/README.md)

[Follow-up benchmark of both server policies](policies.md)

**Recommendation from the first run.** Test whether an answer is supported by retrieved text before raising the global score floor. Separately test graph reranking that preserves direct hits. The strongest failure pattern here was returning related memories that do not answer the question.

These are exploratory local runs. They measure evidence retrieval and synthetic controls. No paid calls, model judgments, official scores or release gates were involved. [Reproduction and input pins](../../../experiments/controlled/README.md) · [Integration notes](../../../docs/session_controlled-retrieval.md)

## Raw history and graph expansion

[LongMemEval-S canary](canary.json) · 30 eligible questions, five per type, 1,416 session writes. A hit requires all labelled answer sessions within ten results. The forced empty and exhaustive controls scored 0 and 30 by construction.

| Retrieval | Complete | Change from comparison | Paired 95% interval, percentage points |
|---|---:|---|---:|
| Raw cosine | 26/30 | Baseline | |
| AutoMem C0, no explicit edges | 26/30 | 2 wins and 2 losses against raw | −13.3 to +13.3 |
| C1, sequential edges | 26/30 | No changes from C0 | 0 to 0 |
| C2, expansion enabled | 24/30 | 0 wins and 2 losses against C1 | −16.7 to 0 |
| Raw and C2 fused | 26/30 | 3 wins and 1 loss against C2 | −6.7 to +20.0 |

Expansion introduced 92 results absent from the matched C1 lists. It lost one multi-session and one temporal question. The exact paired p-value for C1 versus C2 is 0.50. This sample gives no compelling evidence of an overall advantage. C0 found some evidence missed by raw search and vice versa. Fusion deserves a larger test with labelled displacement counts.

## Abstention and precision

[Separate synthetic holdout](holdout.json) · 12 documents, 42 new queries. Positive columns require the correct ID in the first five. Negative columns require an empty list. Fixed cutoffs filter returned scores offline. The server adaptive arm uses a fresh call.

| Policy | Literal /12 | Paraphrase /12 | Related but unanswerable /12 | Unrelated /6 |
|---|---:|---:|---:|---:|
| No floor | 12 | 12 | 0 | 0 |
| Server adaptive | 12 | 12 | 0 | 0 |
| Fixed 0.35 | 12 | 10 | 0 | 6 |
| Fixed 0.50 | 10 | 1 | 7 | 6 |
| Top score margin | 12 | 11 | 0 | 6 |
| Heuristic confidence | 12 | 9 | 0 | 6 |
| Heuristic reranker | 12 | 5 | 1 | 6 |

The main risk is a near miss. A memory saying when Lake Hall opens does not identify its owner. Raising the cutoff enough to reject several such matches also eliminated most paraphrase hits. No threshold was selected on this holdout.

[BEAM 100K](beam.json) · First complete conversation, 1,240 chunks and 20 questions. The existing top-100 retrieval proxy passed 18/20. All 18 questions with a labelled source had at least one source hit. Both abstention evidence-absence probes failed. That proxy uses rubric overlap, which differs from requiring an empty list.

## Graph and maturation

[Profile comparison](matrix.json) · 24 synthetic queries, three returned slots, 16 records including stale and foreign controls. Cold direct recall covered 12/16 positive questions. Server expansion covered 11/16 and displaced one labelled record. Neither arm returned an empty list on the eight negative questions.

The larger candidate pool control covered 0/4 linked queries. Degree-penalized traversal, personalized PageRank and query-dependent traversal each covered 2/4, with no other binary changes against that control. Each paired comparison has p = 0.50. These experiments use known writer edges and a candidate pool of 20. Production costs and graph extraction quality are open questions.

All six profiles achieved 11/16 positive hits with expansion. Relevance weighting changed the number of expansion-only IDs from 27 to 31. Decay processed 16 records. Creative association and clustering created nothing, and forgetting preserved all 16. The fixture therefore gives little information about the benefits of successful clustering or forgetting. A repeat of the cold and consolidated runs reproduced all policy counts. The scope, inactive-ID and limit checks passed.

## Lifecycle, chunking and actions

- [Chunk and lifecycle probes](probes.json) returned 12/16 positives in each of four indexing modes. The combined index stored 83 records versus 14 whole parents. All modes returned candidates on all eight negatives. This short synthetic corpus cannot establish performance on long documents. Explicit child deletion was checked. The experiment does not implement automatic child cleanup in AutoMem.
- On four identifier probes, normalized whole-identifier matching isolated 4/4 targets versus 2/4 for substring matching. In the structured simulation, whole-row replacement preserved all unaffected facts in 0/3 updates. Atomic storage and selective replacement each passed 3/3. Dependencies with alternative support exposed two unnecessary suppressions under recursive invalidation. Rechecking affected conclusions removed those errors with 14 checks versus 24 for checking every conclusion. These are client-side prototypes.
- [DC-Bench](dc.json) found the changed step at five in 10/16 histories and in both arms of 4/8 pairs. One fact-change pair per domain was tested. No fixed reader or agent ran. The synthetic routing reader in probes.json is only a wiring control.
- [Mem2ActBench](mem2act.json) included 499 turns across four tasks. The pinned release contains 558 tasks. Of those, 15 had unresolved source IDs and ten had empty source lists. The L2 inferred label failed literal matching even in full history and oracle evidence. Literal overlap is unsuitable as an action score. Generation stayed disabled.

## Provenance and constraints

AutoMem base `db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb` with the local evaluation clock patch, evals base `ebb79c276fe117054611fe294ead88f30d41148b` plus this change. Local BGE-small revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`, 384 dimensions. Python 3.12.14. Compose pins both stores. All public dataset replays were cold. Only the synthetic profile comparison ran maturation. Concurrent CPU workloads and cached vectors make timing fields unsuitable for production comparisons. Final launcher hardening disabled dotenv loading and suppressed HTTP error bodies. Raw questions, answers, service tokens and model files are excluded.
