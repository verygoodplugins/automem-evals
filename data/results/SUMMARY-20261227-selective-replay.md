# Selective expiry and historical replay, 27 December 2026

[First local pilot](SUMMARY-20261227-local-lifecycle.md) · [Expiry results and commands](../../experiments/local_pilot/SELECTIVE.md) · [Chronological replay](../../experiments/local_pilot/historical/REPLAY.md) · [Recorded response comparison](../../experiments/local_pilot/historical/OBSERVED.md) · [CPU lab](../../experiments/local_pilot/lab/RESULTS.md)

## Briefings

**Selective expiry supported all 15 reader answers on the five fictional projects.** The policy expires a complete, trusted transient field at the next day's anchor. When a briefing also contains one confirmed past-tense assignment, the frozen extraction must preserve the role, person and tense. The experiment copies the original clause and verifies its source link and both stores before scheduling expiry. Uncertain material stays current. Every original stays available in history.

The trial expired 20 transient sources and two with verified notes. Two extractions changed tense and one abstained, so those three originals stayed current. All arms used fixed BGE embeddings. The reader saw only the question, mode and retrieved passages. Full phrase support requires the answer and expected term to occur in visible evidence.

| Synthetic treatment | Supported answers | Current details in top five | Original first in history | Old briefing rows in outcome results |
|---|---:|---:|---:|---:|
| Unchanged | 13/15 | 5/5 | 5/5 | 22/25 |
| Next-day expiry | 10/15 | 0/5 | 5/5 | 0/12 |
| Generated fact and expiry | 13/15 | 4/5 | 2/5 | 0/15 |
| Transient only | 14/15 | 5/5 | 5/5 | 8/16 |
| Selective expiry | 15/15 | 5/5 | 3/5 | 3/16 |

All five original sources remained in the top five for historical questions. Moving two details to linked notes reduced obsolete rows but displaced two originals from first place. Selective expiry still ranked only three outcomes first. Three independent runs reproduced the new arms. A cache-only reader pass reproduced all 30 answers, with 20 new synthetic generations needed on the initial pass. The model was the same resident Qwen4 through oMLX and Splash, one request at a time. No generation ran in serving recall.

The fixture uses a narrow grammar informed by earlier results. The extractor and reader share one model. The [blinded review](../../experiments/local_pilot/reader_review.py) prepares 45 comparisons in both orientations. No independent votes have been collected. The [earlier judge controls](SUMMARY-20261227-local-lifecycle.md#interactive-service-and-judging) found order sensitivity and inconsistent decisions. Keep automated preferences disabled. Test unseen templates, negation, corrections, delayed writes and summary validity before choosing a rule for live data.

## Historical evidence

**The verified cached reconstruction finished within the two-hour target across all three policies.** The repeat matched every scheduled score trace, ordered result, visible packet, token count and reader decision from the first scale run. The timer includes setup, the lead-in, all scheduled work, the full year, client rendering, cleanup, final verification and extractive reading. It excludes cache preparation and independent evaluation. Separate trials overlapped on a shared Mac. Each trial ran its three policies serially. Use the result for local capacity planning only.

The [static semantic control](../../experiments/local_pilot/historical/SEMANTIC.md) matched across independent local restores and reversed order. The [event reconstruction](../../experiments/local_pilot/historical/EVENTS.md) then used successful activity from a closed SQLite backup. It separates directly observed access from inferred touches. Probe responses and later replies never feed the simulation. Calibration and sealed groups stay out. The original query encoder could not be established. A single pinned local BGE encoder serves documents and questions in every arm.

Run the observed events alone first. Then add previously unseen source IDs from a paired archive, selected by a fixed hash. Admit the supplement only after its unzoned snapshot date has passed everywhere. Preserve original ages without backdating availability. This creates a step in the corpus size. It cannot reconstruct missing edits, unseen clients, worker versions or continuous production enrichment.

The clock covers a lead-in and a full year. It schedules daily decay, weekly association discovery and monthly clustering on isolated FalkorDB and Qdrant stores at rates 0.010, 0.005 and 0.020. The stock label selects the reference rate. All arms use the research clock, deterministic discovery order, direct ingest, prefetched relationship counts and grouped writes. In the scale trial an exclusive writer omits exact repeats of acknowledged scores. Each probe traverses the pinned MCP client, local product recall route and response renderer. A frozen extractive reader sees only the displayed text. All private material, counts and timing reports stay outside Git.

The initial scale run exposed a graph result limit that truncated the final edge digest. The corrected verifier checks contiguous pages against an independent count, all explicit directed links, each summary's number of source links and each embedding against its frozen vector. The earlier digest cannot establish complete readback.

Across rates, the scale trial changed stored relevance, generated associations, summaries and the number of score writes. Ordered IDs, source excerpts and reader selections stayed the same. A few rendered relation counts differed. The default ranking weight for relevance is zero. Association discovery and clustering still depend on the relevance threshold. In particular, comparing every pair of eligible vectors makes clustering sensitive to how long the slower policy keeps sources above the threshold.

Many original top-five slots referred to IDs unavailable at the reconstructed call time. Report those separately from differences among available sources. A change to the displayed relation count can change the text with identical IDs. On the observed log a longer relation payload also coincided with fewer results fitting in the client response budget. Equality at the top of a list cannot certify that the full evidence reached a reader. Historical responses provide observations, without independent correctness labels.

## Server decision

Keep the candidate disabled. The [two CPU replications](../../experiments/local_pilot/lab/RESULTS.md) reproduced score parity and 3.95× and 4.71× faster grouped maintenance on a fixed synthetic chain. The [concurrent edit and disconnect controls](../../experiments/decay_batching/observed/local-arm64/README.md) found stale scores and partial writes.

A separate local AutoMem candidate based on `b221adc` prefetched relationship counts in windows and guarded individual writes. In the server experiment, the paired checks across 144 synthetic HTTP requests matched on ranking, content and scores. Previews were consistently faster. Applied maintenance was slower on both mixed fixtures in two projects. A modest improvement on the chain reversed on repeat. All 11 injected pre-commit conflicts were rejected. A forced disconnect and a subprocess crash each left one divergent score. Repeating the operation detected the problem without repairing it. The comparison used a shared host and a different product revision from the historical experiments.

Require version checks across all scoring inputs, including access and relationship changes. Record pending vector work atomically with the graph revision, reject superseded retries and verify repair across a restart. Repeat the visible-recall checks under edits and faults. Time the guarded write path serially against stock before enabling it.

No production data was modified. No private requests were sent to a generative model or the CPU lab. Paid inference spend was zero. Treat this as local research only. Official benchmark results remain in the server repository.
