# AutoMem lifecycle pilot, 27 December 2026

[Reproduce](../../experiments/local_pilot/RUN.md) · [Clock](../../experiments/local_pilot/clock/README.md) · [Worker protocol](../../experiments/local_pilot/inference/README.md) · [Historical controls](../../experiments/local_pilot/historical/README.md) · [Maintenance replication](../../experiments/decay_batching/observed/local-arm64/README.md)

**Keep the product defaults.** Expiring briefings helped retrieve decisions, but every fact available only in the expired text disappeared from current recall. Saving a linked note recovered all five details with reviewed text and four with Qwen extraction. Only three of the five generated-arm reader answers about those details were fully supported by a visible passage. The next comparison should test selective expiry when the durable fact is supported and retain the original briefing when extraction abstains or loses context.

## Briefing retention

The [earlier synthetic suite](../../experiments/lifecycle/README.md) passed its stable checks on this Mac. Two fresh reference seeds produced identical ranks, rounded scores and visible text on 15 requests in opposite orders. Each had 60 additional serial requests after warmup. Reference p50/p95 were 11.41/17.91 ms and replica p50/p95 were 8.56/11.96 ms. Probes left stored properties, edges and vector payloads unchanged. The four policy arms reproduced the original top-five metrics and ranks. A second run reproduced all 75 frozen input packets byte for byte, including the generated arm.

Five fictional projects each have five briefings, one outcome and a detail in one briefing. Each column except the last counts projects. The reader receives only the question, current/history mode and up to five full content strings from HTTP recall. It never sees the expected answers. A supported answer must include the expected term and be a contiguous phrase in one visible text after case and punctuation normalization. This literal check can miss paraphrases and cannot establish general entailment.

| Policy | Outcome @1 | Outcome @5 | Current detail @5 | Original in history @5 | Supported reader answers / 15 |
|---|---:|---:|---:|---:|---:|
| Unchanged | 3 | 3 | 5 | 5 | 13 |
| Next-day expiry | 5 | 5 | 0 | 5 | 10 |
| Handwritten fact only | 3 | 3 | 5 | 5 | 13 |
| Handwritten fact and expiry | 3 | 5 | 5 | 5 | 15 |
| Generated fact and expiry | 3 | 5 | 4 | 5 | 13 |

In the unchanged arm, 22 of 25 outcome slots held old briefings. With handwritten notes and expiry, none of 15 returned rows did. The weekday fixture sets `t_invalid` at the following day's anchor, preserving the original in history. Notes carry a `DERIVED_FROM` edge. The handwritten arm is an upper bound. The generated arm prefixes the source project title and otherwise uses the frozen output. Retrieval of a derived record alone does not establish accuracy.

The extractor abstained on all 20 no-detail sources and one of five positive sources. Four outputs contained both the role and name, but none exactly copied the target clause. The initial name-only answer check accepted four current details. Full phrase checking rejected one answer containing an additional unsupported word. That leaves three supported details, one abstention and one unsupported attempt. In all five arms the reader recovered the five names in history. History **source** recovery is scored separately by ID.

A [separate stress case](../../experiments/local_pilot/expiry_audit.py) expired six similar linked sources. The day-30 cluster still created a summary containing expired text and six links. The summary had no expiry. Neither the originals nor the copy appeared in the tested current query. History returned all six originals. Check summary validity and other retrieval paths before assuming expiry propagates through consolidation.

## Three decay rates

The [controlled experiment](../../experiments/local_pilot/briefing.py) kept the graph and BGE encoder fixed, reset access to the event timestamp, and invoked the pinned scheduler's decay operation with threshold 0.3. All 30 graph scores agreed with their vector payloads within 0.000001. Reference and alternate rates ran at relevance weight zero and separately at 0.20. The day refers to the maintenance clock. The HTTP service sees a static corpus in the past.

| Rate per day | Mean relevance at day 30 | Records above 0.3 | Mean at day 365 |
|---|---:|---:|---:|
| 0.005 | 0.518311 | 30 | 0.210000 |
| 0.010, stock | 0.451891 | 30 | 0.210000 |
| 0.020 | 0.343582 | 25 | 0.210000 |

Both alternatives changed all 30 stored scores at day 30. At stock weight, no returned score or order changed. At 0.20, each alternative changed returned scores on all 15 requests without changing ranks. A separate two-record clock test reverses the order at weight 0.20. By day 365 every static source reached the importance floor, 0.7 × 0.3. The growing workload below keeps introducing young sources. The rate also changes which records can participate in associations and clustering, even at zero relevance weight.

## Annual workload

**23 min 24 s for the three cached synthetic policies with disposable stores.** The [stage measurements](lifecycle-20261227/observations.json) put this control inside the two-hour budget. The product and private trials have different coverage. The full historical target remains unverified.

The [clock](../../experiments/local_pilot/clock/README.md) matched a 43,201-poll minute loop using 43 polls. A restart midway produced the same full checkpoint. The extra bootstrap minute exercises the first monthly cluster. The independent stock cross-check matched 35 ordered jobs and 19,260 decay scores over three rates. The exact annual horizon starts on a fresh graph. The first minute initializes scheduler cursors. Every policy ran all 364 due daily decays, 52 association passes and 12 clustering passes. Forgetting and identity were disabled as in the pinned defaults.

Each arm processed 5,000 creations, 50 edits, 500 explicit links, 100 scripted accesses, 50 invalidations, 10 deletions and 105 evidence probes. Each had 728,649 eligible score updates, including 45,892 on expired records. The incident graph was allowed to evolve with each policy. All arms returned the expected source and fact in the 103 answerable probes and excluded the prohibited ID in both negative controls. All ranked ID lists were identical at weight zero. These easy synthetic lookups check wiring and chronology.

| Rate | Mean final scored source relevance | New associations | Summaries | Noncurrent source memberships |
|---|---:|---:|---:|---:|
| 0.005 | 0.21164 | 3,919 | 604 | 182 |
| 0.010 | 0.19355 | 4,652 | 378 | 141 |
| 0.020 | 0.18318 | 5,854 | 263 | 97 |

Memberships can repeat. The stock rate left 4,990 source vectors and 378 graph-only summaries. The full in-memory annual campaign took 13.95 s cold and 11.82 s warm, including the persistent ledger. The first arm computed 5,155 deterministic fixture outputs, shared by the other arms. All 15,465 warm requests were cache hits. An edited request missed once and then hit. The exact 30-day, 500-source campaign took 1.24 s cold, 0.87 s warm and 15.01 s with disposable stores across all three policies.

The [database workload](../../experiments/local_pilot/store_shadow.py) mirrors state at job boundaries and reruns the pinned stock scorer against FalkorDB with grouped writes to FalkorDB and Qdrant. The clock performs association discovery, clustering and ranking in memory with fixed one-hot topic vectors. The worker uses deterministic permit extraction and reading. No annual request invokes a generative model. The real BGE and Qwen trials above are separate. A complete historical AutoMem replay still needs the actual semantic candidate path, asynchronous worker effects, compatible historical query vectors, representative model requests, client rendering and independently calibrated judgments. Do not extrapolate a product SLA from this control.

| Rate in execution order | Total seconds | Grouped decay seconds | Sync seconds | Readback seconds |
|---|---:|---:|---:|---:|
| 0.010 | 407.615 | 399.699 | 2.266 | 0.188 |
| 0.005 | 420.050 | 410.600 | 2.587 | 0.136 |
| 0.020 | 575.769 | 564.584 | 3.002 | 0.290 |

Elapsed time was 1,403.883 s including setup and parity inside the campaign, excluding Docker startup and teardown. Grouped decay accounted for 97.9%. Each of the 2,185,947 buffered scores matched the clock before writing, averaging 1,557 comparisons per elapsed second. Final verification covered directed links, graph scores and all 14,970 remaining source ID and payload pairs. Maximum graph score error was below 5 × 10⁻¹⁶ and vector payload errors were below 0.000001. All 15,465 fixture requests hit the cache again. There were no failed jobs, pending jobs or pending events.

Python used 101.182 CPU seconds and peaked at 144.16 MiB resident. Across 176 samples of the two database containers, observed combined memory peaked at 991.4 MiB and CPU at 39.11% of one core. These are sampled values, excluding VM overhead. This single serial run shared a desktop with other work. Each policy had its own graph and collection inside the same server processes. Policy, execution order, evolving graph and host load are confounded. Repeat in randomized order on an isolated host before attributing the slower third run to its decay rate.

## Interactive service and judging

The [worker](../../experiments/local_pilot/inference/README.md) used the one pinned Qwen4-35B-A3B-oQ4e-splash through oMLX 0.8.9 and Splash 1.9.1. Temperature zero, seed 42 requested, thinking disabled, output capped at 64 tokens. No second model was requested. On five short interactive proxy pairs, median first token rose from 41.60 to 44.32 ms and the slowest sample rose from 52.63 to 99.66 ms. Keep concurrency at one. Real voice latency, cancellation delay, sustained throughput and evictions remain unmeasured.

Initial reader work across the four primary arms used 50 generations and 10 hits in 56.813 s. Extraction used 25 generations. The generated arm used another 14 generations and one hit in 15.832 s. Combined initial generation usage was 11,609 prompt and 315 completion tokens. The immediate reader repeats hit all 75 entries in 1.330 s and 0.013 s, respectively. A separate offline check reused the 25 extractions too. These reader times exclude extraction, retrieval and database preparation. The model was never called from serving recall.

The [judge controls](../../experiments/local_pilot/judge_controls.py) use 20 independently scripted comparisons in five fictional project groups, with explicit answers, stale alternatives, ties and insufficient evidence. No Qwen-generated candidate was sent back to Qwen for grading. The initial JSON protocol failed validation on 31 of 40 decisions. Only one pair was complete in both orders. Token counts for those rejected calls were unavailable. The follow-up protocol indexed one quoted span per side. It produced 12 stable matches, four order-sensitive pairs and four incomplete pairs. Thirteen of its 36 parseable verdicts conflicted with the per-side assessments. It used 8,590 prompt and 170 completion tokens. The group bootstrap interval for stable agreement was 40–85%. This is a small development diagnostic. Withhold automated preferences until calibration on independently reviewed cases succeeds.

Two [independent review forms](../../experiments/local_pilot/reader_review.py) are ready for a human reviewer. Each presents 20 shuffled pairs twice, with the sides reversed. One uses the scripted judge controls. The other presents the actual reader answers with each side's visible text. The reviewer has no model or policy labels. Keep the forms, keys and annotations outside Git.

## Historical and operational limits

The [private comparison](../../experiments/local_pilot/historical/README.md) restored paired graph and vector backups into two disposable, network-disabled projects. Both reproduced the archived properties, edge directions and multiplicities, payloads and coordinates. Existing cross-store differences in tags, scope, validity and relevance were preserved. All filter-only controls matched across repeats and the stores stayed unchanged. The private manifest retains detailed counts and checksums outside Git. There is no verified matching query encoder or complete version history. These controls demonstrate static repeatability only. The sealed split was not evaluated and no private data reached a model.

[Batching](../../experiments/decay_batching/observed/local-arm64/README.md) was 10.3× faster on the 2,500-node chain and about 3× faster on the smaller mixed graphs in the first run. A second mixed-graph run took much longer overall and showed ratios of 6.10× and 6.55×. Concurrent edits left two stale writes despite agreement across stores. An injected disconnect left 121 different payloads until the same-clock retry. Keep the prototype confined to quiescent data. Require version checks over score inputs and eligibility, durable pending vector work and rejection of superseded retries before considering production use.

The separate CPU lab operator reported 14.056 s stock and 3.557 s median grouped on the original 2,500-node chain, a 3.95× improvement with identical graph scores and vector error below 0.000001. A second chain comparison took 15.286 s stock and 3.248 s median grouped, a 4.71× ratio. Two serial 5,000-record stock passes took 26.875 and 30.802 s. Three simultaneous 5,000-record store pairs used 3.82 GiB of sampled service memory in the capacity trial. These cover the clean pinned prototype only. The operator also confirmed the local v1 job and receipt fixture. Keep timing serial on that host, restrict it to approved synthetic trials, and keep inference and private work on the Mac. See the [runbook](../../experiments/local_pilot/lab/README.md) and [results](../../experiments/local_pilot/lab/RESULTS.md).

The local baseline used evals `9bc903e9d468c6aca7e6b1f57f313e806b4d077a` plus the pilot files in this tree, AutoMem `db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb`, MCP `c0ed7b7d5e3024ed5fe380b7967c07adf65d14b5`, Python 3.12.13, Node 24, Docker Desktop on arm64 and the [pinned images](../../experiments/decay_batching/compose.yaml). Product probes used BGE-small-en-v1.5 ONNX revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55` at 384 dimensions. All runs were local and paid inference spend was zero. Keep the original synthetic fixtures and new runs separate from official benchmark claims.
