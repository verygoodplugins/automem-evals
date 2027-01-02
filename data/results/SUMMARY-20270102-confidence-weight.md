# Should classification confidence change which memories rank first?

**Keep the product default for now.** Giving less priority to a classifier’s certainty helped on average in these retrieval probes, but it displaced some correct first results and did not improve complete evidence on the held-out projects. If we pursue a change, test ignoring confidence inferred from the type classifier while preserving confidence supplied by callers. The global setting cannot distinguish the two. These runs used no paid classifier or judge.

## What reached the reader

Each arrow compares the default weight of 0.05 with zero on the same questions. First counts questions with a cited first result. Sources counts citations recovered in the first five. Complete counts questions with every required source in the first ten for the two public datasets, or within the five-result, 100-word project budget. Wins and losses count individual questions. The first three rows cover **1,233 different probes**. The remaining rows reuse them as controls.

| Workload | Questions | First | First wins / losses | Sources in five | Complete | Complete wins / losses |
|---|---:|---:|---:|---:|---:|---:|
| 90-day projects, mixed | 340 | 180 → 197 | 18 / 1 | — | 286 → 293 | 7 / 0 |
| LoCoMo, offline | 833 | 439 → 449 | 23 / 13 | 674 → 684 | 659 → 665 | 11 / 5 |
| LongMemEval-S, offline | 60 | 43 → 44 | 2 / 1 | 87 → 87 | 54 → 54 | 0 / 0 |
| LoCoMo, high fallback | 833 | 434 → 449 | 33 / 18 | 681 → 684 | 659 → 665 | 21 / 15 |
| 90-day projects, uniform | 340 | 197 → 197 | 0 / 0 | — | 293 → 293 | 0 / 0 |
| LoCoMo, uniform | 833 | 449 → 449 | 0 / 0 | 684 → 684 | 665 → 665 | 0 / 0 |
| LongMemEval-S, uniform | 60 | 44 → 44 | 0 / 0 | 87 → 87 | 54 → 54 | 0 / 0 |

The uniform controls produced no changes in these outcomes. This makes the usual explicit-type benchmark setup a weak test of confidence weighting. Repeated questions share histories, so the counts do not represent independent trials. No product defaults changed.

## What a user would notice

**LoCoMo.** Of 833 questions, 23 gained a relevant first result and 13 lost one under offline classification. For the losses the nearest cited result moved to second place twelve times and third place once. The top five contained some evidence for 11 newly covered questions and lost it for seven others. With a one-chunk citation, the first result improved 20 times and got worse 11 times across 720 questions. A single citation is only a proxy for a direct lookup.

For example, one question asked why someone had left an IT job (conv-47/q107). The cited passage had no pattern match. Another passage containing “picked up” matched the Decision rule. With confidence weighted, that other passage came first. At zero the passage about leaving the job moved from second to first. The opposite happened for a question about who inspired someone to volunteer (conv-41/q073). Its cited chunk had matched both “during” and “when” and fell from second to sixth.

Seven of ten conversations gained first hits with the weight off. The change ranged from three fewer to six more per conversation. Giving unmatched memories high confidence also favored zero on aggregate, but only three first-result wins were shared by the low and high fallback tests. All three conditions returned the same rankings at zero. The normal weight moves different questions depending on how the writer classifies memories.

**90-day projects.** First hits improved by eight on development projects and nine on held-out projects. All seven gains in complete evidence came from day-seven repair questions on development projects. Their shift reports contained “daily”, which the offline classifier recognizes as Habit. On held-out projects no additional questions had complete evidence, even though nine questions about a specific shift detail got a better first result. On day 30 the Fjord gateway question lost a correct first result but still had both needed sources within budget. Neither setting exposed retired text on current queries. Average words used were 45.3 and 46.0 out of 100 respectively.

**LongMemEval-S.** The 60-question sample gained two correct first results and lost one. All 54 questions that had complete evidence in ten retained it, and none gained complete evidence. At five results, the totals conceal a swap. The cited session for preference question `06f04340` moved from fifth to seventh while the cited session for assistant question `1903aded` moved from seventh to fourth. The rankings changed for 57 questions, mostly without affecting the measured evidence.

Median recall time in milliseconds was 90-day projects 15.9 → 16.0, LoCoMo 69.4 → 69.3, LongMemEval-S 170.6 → 173.3. These paired measurements give no compelling reason to change the weight for speed.

## What changed in each pair

[AutoMem’s ranker](https://github.com/verygoodplugins/automem/blob/ff5414d0f7edeb53d0d569e5b866b61940f9ca3e/automem/utils/scoring.py#L256-L309) gives a memory up to 0.05 extra score for confidence. A classifier can be sure a note describes a habit even when the note has little to do with the question. A caller can also supply a confidence value directly. Removing the weight affects both uses.

All eight VPS jobs passed cleanup and used the requested embedding provider without fallback. The CPU lab ran [core after #384](https://github.com/verygoodplugins/automem/commit/ff5414d0f7edeb53d0d569e5b866b61940f9ca3e) with local BGE-small-en-v1.5, 384 dimensions, FalkorDB and Qdrant. The worker alternated which setting went first, changed the score input `SEARCH_WEIGHT_CONFIDENCE` between 0.05 and 0 and verified the weight reported by every `/recall` response. Both requests saw the same store, clock, query vector, question and result limit. Access writes were disabled during probes. There was no rebalancing of other weights and direct relevance weight stayed at zero. Timings cover in-process recall with precomputed query vectors. They exclude indexing, network transit and embedding time.

### What the confidence values mean

- **Offline** runs the [pattern classifier](https://github.com/verygoodplugins/automem/blob/ff5414d0f7edeb53d0d569e5b866b61940f9ca3e/automem/classification/memory_classifier.py#L110-L142) without an LLM. A rule match gets 0.6 to 0.95 and an unmatched memory gets 0.3. We loaded the resulting types and scores into both stores.
- **Uniform** uses 0.9 for all source memories, mirroring the explicit type convention in the standard public benchmark writers. It checks what happens when confidence carries no information about differences between sources. For weak matches the ranker can scale confidence down, so a uniform input alone does not guarantee unchanged order.
- **High fallback** is a LoCoMo sensitivity check. We replaced only the 508 unmatched scores with 0.98, the median of 4,305 previous Luna fallback classifications in the [MemOps study](SUMMARY-20270101-luna-holdout.md). This tests what happens if unmatched memories receive a larger bonus than rule matches. It does not predict how Luna would classify these conversations.

### What counts as evidence

**90-day projects.** We reused the [lifecycle pilot](../../experiments/lifecycle90/README.md) with ten development and ten held-out projects, 15 memories and 17 questions each. Each split shared a store. The mixed condition kept the database and permanent repair decisions explicitly typed at 0.9 and used offline classification elsewhere. The control kept the fixture’s supplied types throughout. Both ran the existing explicit links, access refreshes, retirements, simulated decay, clustering and graph expansion. Complete means every required text fit in five results with inline relations and a maximum of 100 whitespace words. First means the top-level first result was a required text. We separately checked for retired evidence in current responses.

**LoCoMo.** The [evidence adapter](../../experiments/original_index_eval/locomo_adapter.py) grouped the ten conversations into 1,110 text chunks, targeting 850 characters before the date prefix. It yielded 833 questions citing 975 distinct chunks counted per question. It excluded 446 adversarial questions, 694 with ambiguous visual evidence and 13 with missing or unresolved evidence. A hit is a chunk containing a cited turn.

**LongMemEval-S.** The [selection logic](../../experiments/controlled/longmemeval.py) retained ten eligible questions in each of six categories, with 102 cited sessions across 2,888 session records. We excluded histories flagged by the lab input scanner before sampling, skipped abstention questions and ambiguous session IDs, and required all cited sessions to precede or coincide with the question. Each full session was one memory. The lab allowed up to 100,000 characters for this diagnostic. 2,740 sessions exceeded the normal 2,000-character limit. The embedding model still has a finite input window. A hit establishes session retrieval. The exact passage may still be outside the visible context.

For both public datasets we used one exact scope tag per history, fixed timestamps and importance, history mode, no written links, and ten top-level results. Gold IDs stayed outside the search worker. We counted first hits, distinct cited sources in the first five and questions with all cited sources in ten. The fixed result count does not guarantee a fixed token count. These retrieval diagnostics do not measure generated answer quality or replace the official benchmark scores.

The [scope totals](confidence-weight-20270102/by-scope.csv), [questions with changed evidence outcomes](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/confidence-weight-20270102/changes.csv) and [job IDs with script and fixture digests](confidence-weight-20270102/jobs.csv) preserve the comparison. Gain and loss columns count questions, including for the source-count metric. The lifecycle receipt counts 600 writes across two conditions, representing 300 distinct source memories. The public benchmark controls reuse their indexed documents.

The [offline replay builder](confidence-weight-20270102/replay/README.md) reconstructs the exact reviewed scripts, public input fixtures and local answer keys. It checks every script and fixture against the recorded hashes.
