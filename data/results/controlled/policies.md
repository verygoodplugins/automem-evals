# Selective graph expansion and evidence-aware abstention

**Keep the recall defaults.** Selective expansion is worth trying on dependency questions when writers supply meaningful edges. Use the complete evidence check for short facts only when an empty response is preferable to a plausible but unsupported result. The excerpt check drops too much useful evidence for general recall.

[Reproduce](../../../experiments/controlled/README.md#selective-expansion-and-evidence-aware-abstention) · [Main run](policies.json) · [Excerpt run](excerpt.json) · [One turn per memory](turns.json)

## Where each policy helps

The main run uses 293 questions across six sets. Each number counts questions with **all** labelled source IDs in the top k, or a completely empty list for an unsupported question. Higher is better in every row. The same question can have multiple required sources. Inline relations earn no credit.

| Set | k | Default | Always expand | Selective | Complete check | Selective + complete |
|---|---:|---:|---:|---:|---:|---:|
| Synthetic literal facts | 5 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 |
| Synthetic paraphrases | 5 | 12/12 | 12/12 | 12/12 | 9/12 | 9/12 |
| Related but unanswerable | 5 | 0/12 | 0/12 | 0/12 | 11/12 | 11/12 |
| Unrelated | 5 | 0/6 | 0/6 | 0/6 | 4/6 | 4/6 |
| Graph fixture, linked | 3 | 0/4 | 0/4 | 1/4 | 0/4 | 1/4 |
| Graph fixture, other positives | 3 | 12/12 | 11/12 | 12/12 | 11/12 | 11/12 |
| Graph fixture, unsupported | 3 | 0/8 | 0/8 | 0/8 | 8/8 | 8/8 |
| Procedure owner or contact | 3 | 1/16 | 15/16 | 15/16 | 1/16 | 11/16 |
| Direct contact | 3 | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |
| Unsupported employment date | 3 | 0/8 | 0/8 | 0/8 | 8/8 | 8/8 |
| LoCoMo chunks | 5 | 101/136 | 95/136 | 101/136 | 101/136 | 101/136 |
| LongMemEval-S answerable | 10 | 26/30 | 22/30 | 26/30 | 26/30 | 26/30 |
| LongMemEval-S unanswerable | 10 | 0/29 | 0/29 | 0/29 | 0/29 | 0/29 |

**Graph selection.** The eight projects each have one typed edge to a procedure owner and one generic edge to a shared hub. Selective expansion retrieved both required memories for every owner lookup and seven of eight contact lookups. Across the 32 questions it returned 16 expanded memories versus 62 with always-on expansion. Despite the net gain of 14, one default success became a miss. The older graph fixture improved by just one linked question. These are hand-authored edges and repeated templates.

Both public corpora have only sequential edges. Selective expansion returned zero neighbors, so matching the default shows it avoided unnecessary traversal results. Always-on expansion gained two and lost eight LoCoMo questions and lost four LongMemEval-S questions. Exact two-sided paired p-values for those differences against default were 0.109 and 0.125. Test genuine semantic edges on a larger independently annotated corpus before changing the default.

**Abstention.** On the 42 short-fact questions, the complete check turned 15 wrong responses into correct empty lists and lost three paraphrases. It also rejected four otherwise successful linked contact lookups when combined with selective expansion. A model trained to extract answer spans can struggle with paraphrases and reasoning across documents.

## Coverage of the evidence check

A complete check can make a decision only when every result fits the input budget. In the main public sets the model made **zero decisions**. LoCoMo had 129 inconclusive and seven skipped checks. LongMemEval-S had 48 inconclusive and 11 skipped checks across both splits. Retaining baseline recall here comes with zero improvement on the 29 negatives.

A second replay split the same two LoCoMo conversations into 788 individual turns. This changes retrieval difficulty, so compare arms **within** this replay. Default and selective expansion retrieved all required turns on 72/136 questions. Always-on expansion scored 74/136, with three gains and one loss. The complete check ran on 128 questions, abstained on 95, skipped seven and returned one inconclusive. Evidence coverage fell to **27/136** with or without selective expansion. Shortening the input fixed the coverage problem but exposed many false rejections.

The separate **excerpt** run allows the model to reject the whole list after reading only a window from each of the top five results. This was the initial prototype. Its losses on the public data prompted the complete-context safeguard, so these datasets are development diagnostics. The final replay using the explicit excerpt option reproduced the initial category-level pass, abstention and expanded-result counts across all five arms.

| Public cases | Default | Selective | Excerpt check | Selective + excerpt |
|---|---:|---:|---:|---:|
| LoCoMo chunks, all evidence | 101/136 | 101/136 | 47/136 | 47/136 |
| LongMemEval-S, all evidence | 26/30 | 26/30 | 16/30 | 16/30 |
| LongMemEval-S, correct empty list | 0/29 | 0/29 | 27/29 | 27/29 |

A useful next test would compare returning the evidence with a low-confidence flag against returning an empty list. Keep the answerable and unanswerable outcomes separate, particularly on temporal and multi-session questions.

## Method and cost

- Checked out AutoMem base `db9150a` with the local evaluation clock and policy changes, and automem-evals base `ebb79c2` with the controlled experiments. Each replay used an isolated HTTP server, FalkorDB graph and Qdrant collection. The default arm omitted both intervention flags. The comparison arms sent `expand_relations=true`, `expand_relations=selective`, the evidence check alone, or selective expansion plus that check. The evidence setting was `true` for the main and turn runs and `excerpt` for the second full run.
- Each arm received the same 384-dimensional BGE-small-en-v1.5 vectors, exact scope, end time and k per question. Some vectors were precomputed locally using the same pinned encoder. Enrichment, JIT, last-access writes and automatic summarization were disabled. This isolates the current recall defaults within a fixed local setup. The canonical LoCoMo-mini snapshot was unavailable. These numbers measure source retrieval and empty lists, with no generated answers, paid APIs or official benchmark claims.
- The synthetic sets used 12, 15 and 17 memories respectively. The graph fixture included an expired record and omitted the cross-project record because standard expansion permits crossing tags. A separate API test checks selective tag isolation. Edges had strength 0.9. Gold IDs and answer text were never supplied as labels to the server.
- LoCoMo used 154 chunks from conv-26 and conv-30 with the existing evidence adapter, excluding adversarial, visually ambiguous and unresolved cases. The turn replay preserved those questions. LongMemEval-S used 1,416 eligible sessions across the first five qualifying questions per type and 1,249 across the 29 eligible unanswerable questions. One of 30 unanswerable histories had duplicate session IDs. Only sessions at or before the question date were indexed.
- The JSON files include category counts, returned expansion counts, timing and paired wins and losses. Intervals use 10,000 question-level bootstrap samples. P-values use exact two-sided McNemar tests without a multiple-testing adjustment. Repeated templates and shared conversations make questions dependent. Treat intervals and p-values as descriptive.
- Median HTTP time on the short-fact set was 37 ms by default, 43 ms for selective, 80 ms for the complete check and 86 ms for both. On individual turns the corresponding medians were 59, 57, 199 and 197 ms. Timings include server inference and exclude client-side embedding. Arm order was shuffled per question. Processes shared CPU and storage and the first model load was cold. The JSON includes p95. Use a dedicated machine for latency decisions.
