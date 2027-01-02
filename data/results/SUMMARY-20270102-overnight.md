# What changed after 13 AutoMem merges?

**Keep both ranking defaults.** The server handles delayed embeddings and repeated consolidation better, and more direct lookups succeeded when memories had realistic types. The full LoCoMo and LongMemEval scores stayed flat. No benchmark here rules out regressions in other workloads. We did see four MemOps questions lose their last cited source within five results.

| Paired test | Measure | Earlier | Develop |
|---|---|---:|---:|
| [LoCoMo](#why-locomo-needs-a-second-measure) | Harness passes out of 1,986 | 1,773 | 1,773 |
| [LongMemEval-S](#where-the-reader-loses-the-answer) | Judged answers out of 500 | 352 | 352 |
| [BEAM 100K](#when-beam-is-worth-running) | Any cited chat in ten, out of 355 labeled questions | 222 | 222 |
| [Mixed-type LoCoMo](#why-the-type-of-memory-matters) | Correct first result out of 833 | 418 | 433 |
| [MemOps](#memops-after-the-merges) | Any cited turn in ten, out of 160 | 147 | 154 |
| [Ninety-day projects](#ninety-simulated-days) | Duplicate groups added on repeat | 6 | 0 |

These are [controlled comparisons](#reading-the-comparison) between `e8e556f` and `a598b41`. Each row answers a different question. The mixed-type subset overlaps the full LoCoMo dataset. The blind answer test below reuses the reflection questions from MemOps.

## What to try next

1. **Help the reader focus.** Choosing the right sessions improved answers on time-based and multi-session questions. Sending only three by rank lost evidence. Keep the ten candidates and test selecting passages within the current budget.
2. **Protect direct lookups.** Keep `SEARCH_WEIGHT_CONFIDENCE=0.05`. The [reflection answers](#does-a-better-summary-help-the-reader) improved when only caller-supplied scores counted, but [90-day projects](#does-confidence-help-outside-memops) lost 36 correct first results. Keep `SEARCH_WEIGHT_RELEVANCE=0` for the separate [age and reinforcement reasons](SUMMARY-20270101-memops.md).
3. **Include BEAM 100K periodically.** Track standing instructions and event order at a fixed context limit. Keep the larger tiers for changes to long-history retrieval, indexing or context selection.

## Why the type of memory matters

The stock conversation harness writes every turn as Context. That can hide the effect of a bonus for Preference and Style memories. We replayed the same 833 questions against both revisions using identical Luna and rule-derived types and confidence scores. Both received the same 1,110 chunks, worded questions, timestamps and embeddings. The paired ranks on develop exactly reproduce the current-policy control in the [confidence comparison](#does-confidence-help-outside-memops).

| LoCoMo cited chunks | Earlier | Develop | Gained | Lost |
|---|---:|---:|---:|---:|
| A cited chunk first | 418 | 433 | 15 | 0 |
| Any in five | 625 | 642 | 17 | 0 |
| Any in ten | 691 | 708 | 17 | 0 |
| All in ten | 642 | 659 | 17 | 0 |

Only 27 lists changed. All 25 questions with the standalone word “go” changed, plus two questions about someone's favorite style of dance. First-place gains spanned seven of ten conversations. The changes match the routing logic removed in [#384](https://github.com/verygoodplugins/automem/pull/384). Previously, “When did Melanie go camping in June?” could promote a programming preference. A coding client can still send an explicit language hint.

This test uses the [evidence-only subset](SUMMARY-20270102-confidence-weight.md). Its purpose is to detect changes in ranking with realistic types. It provides no evidence about the effect on coding queries whose callers omit the language.

## MemOps after the merges

We replayed 40 histories spanning 50 days with the same stored types, confidence values, timestamps and expired turns on each revision. The labels come from the [earlier Luna comparison](SUMMARY-20270102-luna-confidence.md). This isolates server behavior after classification. We included 40 setup probes for validation and scored the remaining 160 follow-ups. All 200 rankings on develop reproduced the earlier current-policy control in the [confidence comparison](#does-confidence-help-outside-memops).

| Source retrieval | Earlier | Develop | Questions gaining / losing |
|---|---:|---:|---:|
| First result correct | 67 | 71 | 4 / 0 |
| Any in five | 132 | 136 | 8 / 4 |
| Any in ten | 147 | 154 | 7 / 0 |
| All in ten | 55 | 55 | 0 / 0 |

Twenty of 23 changed lists were reflection questions. All four losses in five results came from that group. Their closest cited turn moved to rank six or seven. To check for harm we compared the two revisions' answers under the blind procedure below, reusing identical inputs. The primary judge passed nine earlier answers and 14 on develop, five gains with no losses. Luna passed seven and 14. On those four specific regressions the primary verdicts were unchanged. Luna upgraded one. This small check cannot rule out harm when a reader needs the source itself.

## Does a better summary help the reader?

A reader with only five slots needs enough information to answer. Counting original source passages misses useful summaries and can reward redundant details. [The previous comparison](SUMMARY-20270102-luna-confidence.md) found eight MemOps histories in which the caller explicitly scored a reflection. This follow-up tests all four questions for each history, using the exact same ranked stores and the same five slots.

The reader was Luna. Each request contained the question and five notes in rank order. It could see neither the reference, retrieval scores, nor which setting produced them. Identical inputs shared an answer, giving 72 unique inputs across 96 cells. The primary judge was GPT-5.4 mini (2026-03-17). It saw individual answers in shuffled order, the notes, the question and the reference rubric. Luna scored the same answers as a sensitivity check. The judges saw no policy names. Three grades in the policy comparison and three in the earlier-revision check needed a repeat request to match the number of criteria in the rubric.

A strict pass requires every requested point, with no forbidden claim, overgeneralization, unsupported claim or incorrect state. Coverage averages the fraction of required points per question. Flagged counts answers with any of those four problems, including otherwise incomplete answers.

| Confidence used for ranking | Strict passes out of 32 | Wins / losses vs current | Coverage | Flagged | Luna strict passes |
|---|---:|---:|---:|---:|---:|
| Current, 0.05 for all | 14 | — | 78.1% | 8 | 14 |
| Zero | 15 | 2 / 1 | 77.1% | 7 | 17 |
| 0.05 for caller scores only | 20 | 7 / 1 | 86.2% | 4 | 22 |

The primary judge recorded net gains for caller-only scoring on five histories and ties on three. B04 illustrates the value of the summary. It helped the reader name the preference for short, direct messages without assuming that all collaboration was unwelcome. In C11, the same policy lost a pass on the study plan. The primary judge flagged an unsupported detail. The second judge disagreed. The judges agreed on strict pass or fail for 67 of 72 distinct inputs.

These are eight related sets of questions, selected because they contain an explicit reflection. The benchmark supplies the summaries and scores them at 0.9. Only one history has an additional speculative reflection at 0.3. The two judges share a single set of generated answers, and one judge is also the reader model. Check whether a summary is supported before favoring it. We still know little about how to treat arbitrary caller scores. Even 0.3 gets a positive bonus against a masked automatic score.

## Does confidence help outside MemOps?

The [offline run](SUMMARY-20270102-confidence-weight.md) suggested that dropping confidence would improve 90-day project recall. With Luna handling the uncertain cases that gain disappears. A setting that favors only caller scores also gives every explicitly marked decision an advantage over automatically classified notes. A question asking for a specific shift detail can get a decision first instead.

| Test | Questions | Current first / complete | Zero first / complete | Caller only first / complete |
|---|---:|---:|---:|---:|
| 90-day projects | 340 | 198 / 295 | 197 / 293 | 162 / 287 |
| LoCoMo cited chunks | 833 | 433 / 659 | 449 / 665 | 449 / 665 |
| LongMemEval-S sample | 60 | 43 / 54 | 44 / 54 | 44 / 54 |

First counts a correct top result. Complete means every required item fits in five results and 100 words for projects, or ten results on the public datasets. A gain in one column can hide a regression elsewhere.

- Project first hits fell by 19 on development projects and 17 on held-out projects with caller scores only. The 36 losses include all 17 held-out detail regressions. None of the three settings exposed retired evidence in a current lookup.
- On the LoCoMo subset, zero won 34 first results and lost 18. It also won 21 complete questions and lost 15. In the LongMemEval sample it won two first results and lost one. Questions with any source in five fell from 57 to 56 and complete in ten stayed at 54.
- Neither public subset has explicit scores. For both, the caller-only and zero settings gave identical scores and rankings. At zero, all 893 public rankings reproduced the earlier offline lists with matching vector digests. The 90-day split digests also matched.

These probes used [core at #385](https://github.com/verygoodplugins/automem/commit/4130ad9652aa13ebc8a0768b4738bd2415aaab40). The rules matched 3,299 writes. For the other 959 automatic writes, we replayed 946 unique Luna responses from the Mac, with one unrecognized type falling back to Context. We supplied 0.9 explicitly for 40 decisions to test the origin of a score. Each policy saw the same memories, vectors and simulated clock. We disabled access writes and varied policy order. The worker tracked which scores came from a caller. The server does not need a new setting for this test.

Median in-process recall times for current, zero and caller-only scoring were 15.7 / 15.5 / 15.3 ms for projects, 73.6 / 73.4 / 73.5 ms for LoCoMo chunks and 183.4 / 178.1 / 180.7 ms for LongMemEval. These exclude model calls and query embedding. Treat single-run timings as descriptive.

## Where the reader loses the answer

On LongMemEval-S, both revisions passed 323 of 470 answerable questions and 29 of 30 abstention questions. The first ten results contained every cited session for 430 of the answerable questions. Luna still missed 113 of those 430. A higher source hit rate alone cannot explain or solve those misses.

We tried two follow-ups on develop with the same reader and judge.

| Reader input | Questions | Ten-session baseline | Follow-up | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| Only cited sessions, selected with the key | 430 | 317 | 345 | 50 | 22 |
| First three sessions, no key | 500 | 352 | 338 | 36 | 50 |

The first test takes only questions where all cited sessions were already present. We kept those sessions in rank order, a median of two, and changed nothing else. The reader never saw the key or reference answer. Time-based questions improved from 72 to 86 of 113. Multi-session questions rose from 69 to 81 of 101. Sixty-three answers remained wrong in both conditions. This diagnostic uses information unavailable to a real retriever, and citations can omit useful context. It measures the opportunity to help the reader focus.

The second test reduced input characters by 69%. On the 352 answerable questions where three results still gave complete evidence, the reader improved from 277 to 292 passes. But 78 other questions lost complete coverage. Passes fell from 40 to 13 on that group. Overall, multi-session questions fell from 83 to 67 of 133, even as time-based questions rose from 80 to 85 of 133.

**Recommendation.** Keep ten candidates. Test whether a reader that selects relevant passages from those candidates can match or beat 352 passes without increasing the input budget. Require it to preserve multi-session accuracy and direct lookups on a separate set before shipping. The numbers here are single generations, with exact inputs deduplicated and one judge.

### A real first-place improvement, with a remaining edge case

Question `9ea5eabc` asks where someone went on their most recent family trip. Earlier code treated “go” as a programming language. The [tag matcher](https://github.com/verygoodplugins/automem/blob/a598b410e328c4988baaf0e8425a5f1eeb71b755/automem/utils/scoring.py#L84-L101) also accepts substrings. An unrelated session ID happened to contain `Go`. That gave it a 0.45 bonus ahead of the cited session. On develop the cited session moved from second to first, but the answer was still wrong. This was the only LongMemEval list that changed.

A [direct check](overnight-20270102/context-case.txt) on both versions removes just those two letters from the tag. The bonus disappears. On develop, typing an ordinary question no longer causes the problem. Supplying `language=go` still rewards the opaque ID. Test matching complete language components against tags such as `language:go`, with a control for projects whose names merely contain those letters.

### Why LoCoMo needs a second measure

Both revisions received 1,773 passes out of 1,986, including 424 of the 444 questions requiring a judge. Only 1,295 of 1,982 questions with citations returned any cited turn in ten results. Among 1,973 questions with fully mappable citations, 498 lacked a cited turn even across the full ranked list. The scoring harness still passed 368 of those 498, including 140 of the judged cases. Some uncited passages may contain the same information. The scorer can also inspect reference turns separately, so a pass alone cannot establish that retrieval worked.

The 34 changed lists in full LoCoMo all exchanged copies of identical text from different sessions. None changed the first five IDs. Two changed IDs in the first ten. All 1,986 ordered text lists were identical. The session timestamps and identifiers can still differ.

## When BEAM is worth running

The complete 100K tier covered 20 conversations, 29,902 chunks and 400 questions per revision. All ranked lists matched. The useful finding is how much information is available deeper in the list. Of the 355 questions with cited chats, 222 found a cited chat in ten. Another 90 found one at positions 11–100. The remaining 43 found none in 100. A reranker could potentially help the middle group without giving the reader more text.

| BEAM 100K task | Labeled questions | Any in ten | Any in 100 |
|---|---:|---:|---:|
| Following instructions | 40 | 3 | 15 |
| Ordering events | 40 | 11 | 36 |
| Following preferences | 39 | 14 | 30 |
| Resolving contradictions | 40 | 39 | 40 |
| Reasoning about time | 40 | 40 | 40 |

These are selected categories. See the [BEAM breakdown](overnight-20270102/comparison.csv) for the other categories. All cited chat IDs resolved to stored chunks. We independently compared source IDs parsed from chunk text with the adapter's source metadata. They agreed. Only 97 questions found **every** cited chat within ten results. Twelve questions cite more than ten chats and cannot meet that threshold with one chat per chunk.

A request for a login example can depend on a much earlier instruction about formatting code. That query may contain none of the instruction's terms. Event ordering presents a different challenge. A typical question cites five chats. The large gap between ten and 100 suggests trying to select distinct supporting events from the candidate list. A source hit alone cannot establish that the answer got the order right.

We also sampled the first conversation at each of two larger sizes, with 20 questions apiece. Both revisions returned a cited source in ten results on 10 of 17 labeled questions at 500K and 10 of 18 at 1M. One deeper 1M result swapped identical text. A single conversation per tier is enough to check that the pipeline works at that size. The different questions and small samples do not establish how accuracy scales.

## Changes that a retrieval score can miss

We compared [the starting revision](https://github.com/verygoodplugins/automem/commit/e8e556f56d9bf0df74f6a446cd594076a1027c9e) with [develop through #360](https://github.com/verygoodplugins/automem/commit/a598b410e328c4988baaf0e8425a5f1eeb71b755), covering [13 merged changes](https://github.com/verygoodplugins/automem/compare/e8e556f56d9bf0df74f6a446cd594076a1027c9e...a598b410e328c4988baaf0e8425a5f1eeb71b755). The six-note test used actual BGE vectors, FalkorDB and Qdrant in isolated VPS jobs.

- **Delayed embeddings.** We withheld one vector, returning it after 0.5 seconds of simulated polling or immediately after the worker finished if it never waited. The earlier worker found no neighbors. With [#297](https://github.com/verygoodplugins/automem/pull/297), the worker found all five. Both found five with the vector already present. Five neighbors produce ten directed edges. The controlled delay tests the race, not wall-clock throughput under load.
- **Repeated consolidation.** After three passes the old database had three summaries and 18 links for the same six notes. With [#360](https://github.com/verygoodplugins/automem/pull/360), it had one summary and six links. The second and third passes updated the existing summary.
- **Invalid edits.** A confidence of 2, negative importance and whitespace-only content each returned HTTP 200 on the earlier version. With [#378](https://github.com/verygoodplugins/automem/pull/378) and [#379](https://github.com/verygoodplugins/automem/pull/379), all three returned HTTP 400.

### Ninety simulated days

The [six-way replay](overnight-20270102/cycle.csv) ran 340 questions about 20 synthetic projects at days 1, 7, 30 and 90. The first five results and their inline relations share 100 words. All required source texts must fit. We separately scanned the entire response for retired material.

| Configuration | Complete on each revision, out of 340 |
|---|---:|
| No links | 263 |
| Native semantic links and expansion | 263 |
| Written links, inline only | 300 |
| Written links and expansion | 293 |
| Written links, expansion and clustering | 293 |
| Written links, expansion, clustering and decay | 293 |

None of the 2,040 paired checks changed completeness. No current response exposed retired evidence. In the clustering condition the old revision had five duplicate groups at day 90. Repeating the final pass added six more. Both counts were zero on the new revision. The summaries still grouped notes from different projects. None of the returned rows were summaries. Avoiding duplicate storage and improving which information a summary conveys are separate questions.

The [local synthetic comparison](overnight-20270102/synthetic.md) passed 70 requests per revision. Local Python unit tests passed 1,347 on the earlier revision and 1,457 on develop, with 27 skipped and 20 deselected on each. The local tests used placeholder embeddings and excluded live and integration cases. Real vector retrieval ran on the VPS.

## Reading the comparison

This is a paired regression test for AutoMem. The numbers are specific to this configuration and should stay separate from the published product baselines. [Job receipts](overnight-20270102/jobs.csv) identify each public server revision, worker and fixture by SHA. [Paired counts](overnight-20270102/comparison.csv) give wins and losses by task. [The audit](overnight-20270102/audit.csv) separates changes of IDs from changes in the ordered texts. [Timing](overnight-20270102/latency.csv) covers in-process recall with precomputed query vectors, including secondary speaker retrieval where applicable. These are single runs on a shared VPS.

### What stayed fixed

The VPS ran BAAI/bge-small-en-v1.5 with 384 dimensions. Each job used new FalkorDB and Qdrant stores. We pinned the clock, used deterministic IDs and disabled access writes during measurement. We verified identical vector digests between revisions. The public conversation tests isolated each history by tags and used the core harness's memory formatting and query parameters. They used synchronous batch writes without background enrichment. No graph edges were present in those tests. Those choices isolate ranking from enrichment timing. The 90-day and delayed-vector tests exercise the graph separately.

The conversation fixtures use public benchmark text. We removed credential-shaped substrings from both sides before upload, including 21 replacements in LongMemEval and 37, 37 and 50 in BEAM 100K, 500K and 1M respectively. All questions remained. We raised content limits to retain long sessions, disabled automatic summarization, and checked counts. The VPS received no API keys or reference answers. A trusted local process handled paid prompts and cached exact matches across revisions. Identical prompts get identical outputs by design. That prevents model randomness from masquerading as a server change.

### What the scores mean

- **LoCoMo.** The full run uses 10 conversations, 5,882 turns and 1,986 questions. We preserved the [core harness](https://github.com/verygoodplugins/automem/blob/a598b410e328c4988baaf0e8425a5f1eeb71b755/tests/benchmarks/test_locomo.py) limits, temporal hints, multi-hop handling and speaker lookups. The standard scorer can look up reference turns separately. Its deterministic path uses the server's 100-result response cap for that lookup, and its category-five judge sees the reference turns directly. We used the core scoring functions offline with optional embedding similarity and LLM extraction off, and GPT-5.4 mini for the 444 questions requiring judgment. Two other category-five questions have supplied answers. Four questions lack citations and nine evidence IDs cannot be mapped. All questions count toward answer scores. Only cited questions count toward source hit rates.
- **LongMemEval-S.** The [core baseline](https://github.com/verygoodplugins/automem/blob/a598b410e328c4988baaf0e8425a5f1eeb71b755/tests/benchmarks/longmemeval/test_longmemeval.py) stores whole sessions. We retained all 23,867 session occurrences, including repeated session IDs. Evidence uses unique session IDs among ten results. Luna answered from the returned sessions using the standard chain-of-note prompt. GPT-5.4 mini graded the answer against the reference, with a separate instruction for abstention. The reader is a deliberate cost-controlled substitution.
- **BEAM.** The [repository's retrieval proxy](../../runners/beam_retrieval_eval.py) looks for cited chat IDs in the retrieved pieces and measures rubric word overlap. We count any cited chat at each cutoff only on questions with source labels. This cannot tell whether an agent answered correctly or recovered every detail.

Local [model usage](overnight-20270102/usage.csv) records actual response models, token counts, cache activity, estimated charges in billionths of a dollar and median request times, separate from VPS recall. Price estimates use [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) and [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) rates. The budget guard counts all inputs at the highest applicable rate.

### Interrupted writes

Three of 25 LongMemEval batches on develop needed an extra attempt. Qdrant disconnected during a batch write 4.65–4.87 seconds after the last successful write. The synchronous benchmark rejected the partial store and reran each batch in a fresh job with identical script and fixture hashes. None failed on the second attempt. We saw no such disconnects on the earlier revision. The cause remains open.

In a separate check, we enabled the normal background embedding worker on each revision. All 21 writes per version succeeded when we varied the interval up to 5.5 seconds, concentrating on the observed window. We then deliberately interrupted one six-note batch per revision. All six queued vectors were present in 0.631 seconds on the earlier revision and 0.684 seconds on develop. All 132 vectors per revision matched the expected BGE embeddings and recall returned notes from the recovered batch. This checks an interrupted write, not sustained downtime or loss of the queue on process restart.

All 146 completed VPS jobs reported cleanup. The [five excluded attempts](overnight-20270102/excluded.csv) also reported cleanup. Two concerned worker checks, a reused variable and a mistaken assumption that every MemOps group had one caller score. We fixed those checks and reran both. The fixed nightly job passed in its own reserved window on a different revision. Its timings are excluded.

### Timing and cost

| Median recall in milliseconds | Earlier | Develop | Earlier p95 | Develop p95 |
|---|---:|---:|---:|---:|
| LoCoMo | 220.3 | 215.6 | 1,328.5 | 1,308.4 |
| LongMemEval-S | 174.3 | 178.7 | 208.7 | 224.1 |
| BEAM 100K | 120.6 | 122.1 | 216.0 | 218.2 |

LongMemEval's slower tail is worth watching. Median changes across its 25 batches ranged from 26.6 ms faster to 41.3 ms slower. Twelve batches got slower and 13 got faster. Most develop batches ran before the corresponding earlier version, so changes in VPS load could contribute. This single comparison cannot establish a lasting speed change.

Estimated OpenAI spend was **$4.09 of $5**. The three additional classification workloads used about $0.036 of the $0.50 sublimit. Charging all input tokens at the highest applicable rate still puts combined usage below $4.11. The two ledgers settled without ambiguous requests. No paid calls ran on the VPS.

[Evidence guide and offline verification](overnight-20270102/README.md)
