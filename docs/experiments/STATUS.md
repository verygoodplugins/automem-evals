# Experiment Status

Historical AMB snapshot: LoCoMo, PersonaMem, BEAM-100K values retained from the index generated 2026-06-22T20:26:29+00:00 because the raw archives are unavailable. These are historical values, not fresh AMB results. Source: origin/main@35fa73d, docs/experiments/index.json; full source commit/hash recorded per retained row in index.json.

Generated: `2027-01-02T12:46:48+00:00`

Refresh with `python3 data/results/postmerge-20261022/refresh_dashboard.py`.
Edit `docs/experiments/registry.json` instead of hand-editing this dashboard.

## Thread Overview

- `EXP-PR289-VOYAGE-INPUT-TYPES` **PR #289 Voyage input_type roles (VOYAGE_INPUT_TYPES off vs query)** - `superseded`; Embedding recall queries with Voyage input_type=query against untyped stored vectors improves /recall ranking without a re-embed. Decision: Superseded by EXP-GATED-FLAG-SWEEP, whose keyword-bag BEAM slice gave the first CI clearing zero (+0.020 MRR@10) and reversed the keyword-query worry raised here. Artifacts: 23. Updated: `2026-11-13`.
- `EXP-BEAM-SHIM` **BEAM mem0-shim harness** - `superseded`; The upstream BEAM runner can be pointed at AutoMem through a mem0-compatible shim. Decision: Superseded by EXP-BEAM-RETRIEVAL and EXP-BEAM-JUDGED; keep artifacts for historical comparison. Artifacts: 17. Updated: `2026-04-24`.
- `EXP-AMB` **Agent Memory Benchmark adapter and submission** - `parked`; AutoMem can be evaluated against external AMB datasets by adapting benchmark memory and recall calls into the server's native API. Decision: Defer refresh and scaling work until the post-merge baseline is reconciled and the next retrieval change has a matched result. Artifacts: 1. Updated: `2026-10-22`.
- `EXP-BEAM-JUDGED` **Native judged BEAM harness** - `parked`; AutoMem should be measured with BEAM's judged answer task, not only proxy retrieval metrics, to make leaderboard-comparable claims. Decision: Defer refresh and scaling work until the post-merge baseline is reconciled and the next retrieval change has a matched result. Artifacts: 29. Updated: `2026-10-22`.
- `EXP-ORPHAN-FAMA-MEMORA-RELCHAIN` **Undocumented FAMA, Memora, and relation-chain result clusters** - `parked`; These result clusters likely represent real experiments, but the hypothesis and decision are not recorded in session notes. Decision: Keep parked until someone reviews the raw outputs and either backfills records or deletes the artifacts. Artifacts: 6. Updated: `2026-06-22`.
- `EXP-MATURATION` **Memory maturation evaluation concept** - `parked`; Recall quality may improve through maturation or consolidation processes beyond immediate ingestion. Decision: Parked until a concrete maturation runner is prioritized. Artifacts: 1. Updated: `2026-06-17`.
- `EXP-GRAPH-VALUE-20261111` **Controlled graph expansion and scope diagnostic** - `in-progress`; Graph expansion can improve linked-fact retrieval within a fixed context budget without returning foreign, stale, or excessive evidence. Decision: Complete isolated no-judge mini/full benchmarks and record comparisons; independently review scope and limit PRs. Do not infer agent success or general graph value from the combined synthetic replay. Artifacts: 1. Updated: `2026-11-13`.
- `EXP-EVOMEMBENCH` **EvoMemBench self-evolving memory: adapter feasibility and CrossEp-Know smoke plan** - `in-progress`; A tag-isolated AutoMem recall/store backend can be wired into the EvoMemBench CrossEp-Know driver without editing the unlicensed upstream tree; supersession (t_invalid, INVALIDATED_BY) can only be credited on the separate InEp-Know FactConsolidation suite. Decision: Track in issue #90 at medium-low priority: runners/evomembench/ adapter plus a 17-episode CrossEp-Know wiring smoke on a local AutoMem endpoint after an owner-approved cap and a spend-guard path. No vendoring of upstream code or data. InEp-Know FactConsolidation adapter is a separate follow-up. Artifacts: 1. Updated: `2026-11-10`.
- `EXP-MEME` **MEME multi-entity and evolving memory: Cascade/Absence/Deletion adapter plan** - `in-progress`; Typed AutoMem edges plus t_invalid supersession may deliver the change event or a propagated value in a single retrieval, closing Cascade/Absence/Deletion without Opus-class write-time cost. Decision: Track adapter work in the MEME issue (pending filing); no paid run until the spend guard supports the paper's models or a non-comparable column is chosen, and the owner approves a cap. Publish per-task accuracy with answerer/judge/cost disclosure only after actual AutoMem runs. Artifacts: 1. Updated: `2026-11-04`.
- `EXP-SELECT-20270102` **Can we shorten a conversation without losing the answer?** - `completed`; Selecting excerpts from ten ranked sessions can reduce distractions without sacrificing direct answers or increasing input tokens. Decision: Keep the reader unchanged. Check independent direct questions before considering the selective approach. Recomputing reply vectors costs about 2.35 seconds per prompt on the CPU lab. Artifacts: 1. Updated: `2027-01-02`.
- `EXP-OVERNIGHT-20270102` **What changed after 13 AutoMem merges?** - `completed`; Mixed-type histories, delayed embeddings and repeated consolidation could reveal changes hidden by standard conversation benchmarks. Decision: Keep both ranking defaults. Include BEAM 100K periodically. Test passage selection from ten candidates while protecting multi-session recall. Artifacts: 1. Updated: `2027-01-02`.
- `EXP-LUNA-CONFIDENCE-20270102` **Does confidence help when the classifier actually uses Luna?** - `completed`; Keeping only caller-supplied confidence could preserve deliberate signals while avoiding incidental ranking bonuses from classification. Decision: Keep the current default. Test answer quality on reflection questions before rewarding summaries or removing classification confidence globally. Artifacts: 1. Updated: `2027-01-02`.
- `EXP-CONFIDENCE-WEIGHT-20270102` **Should classification confidence change which memories rank first?** - `completed`; Removing confidence from ranking could improve first hits and complete evidence without expanding the result budget. Decision: Keep the product default for now. Separate inferred type confidence from explicit user confidence before considering a global change. Artifacts: 1. Updated: `2027-01-02`.
- `EXP-LUNA-HOLDOUT-20270101` **Do better classifications and selective links improve recall on new histories?** - `completed`; Luna without regex shortcuts and quote-checked links could improve evidence retrieval at the same ten-result limit. Decision: Keep inferred links experimental. Test the confidence weight across other data before changing classifier routing or ranking defaults. Artifacts: 1. Updated: `2027-01-01`.
- `EXP-NEUTRAL-RECALL-20270101` **Should ordinary questions activate coding preferences?** - `completed`; Requiring explicit coding context can recover ordinary-language evidence without displacing correct first results. Decision: Use explicit context for coding preferences. Retain hybrid scoring and test grounded links separately before enabling automatic writes. Artifacts: 1. Updated: `2027-01-01`.
- `EXP-MEMOPS-WRITERS-20270101` **Do agent-written links help MemOps retrieval?** - `completed`; Connections written without access to the questions or source labels can preserve useful evidence at a fixed retrieval limit. Decision: Keep the global relevance weight at zero. Check the automatic type bonus on natural-language lookups before adding new relationship types. Artifacts: 1. Updated: `2027-01-01`.
- `EXP-MEMOPS-20270101` **Does weighting stored relevance improve MemOps retrieval?** - `completed`; After decay, giving the stored relevance score more weight should help AutoMem retrieve the turns cited by MemOps at a fixed result limit. Decision: Keep SEARCH_WEIGHT_RELEVANCE at zero. In 80 held-out follow-ups the isolated link bonus raised first-five citations from 119 to 136. Check whether agent-written edges reproduce the gain. Artifacts: 1. Updated: `2027-01-01`.
- `EXP-EQUAL-SCORES-20270101` **Grouped equal scores in the annual decay replay** - `completed`; Older records that reach identical minimum scores can share a Qdrant payload operation without changing daily verification. Decision: Keep the schedule unchanged. Check the gain on the original disk-backed stores before rollout. Artifacts: 1. Updated: `2027-01-01`.
- `EXP-REVISED-ASSOCIATIONS-20261231` **Do explicit instructions to link decisions to services help readers?** - `completed`; Changing the association instructions will produce more inline links and reduce write calls while preserving direct lookups at a matched word ceiling. Decision: Recommend the revised guidance for inline-capable clients. Keep the existing retrieval settings and budget. No global changes applied. Artifacts: 1. Updated: `2026-12-31`.
- `EXP-THREE-WAY-20261231` **Do agents adopt inline links across conversations?** - `completed`; Explicit relationship guidance improves capture, and optional inline links reduce write calls without costing direct recall. Decision: Keep global instructions unchanged. Test whether explicitly allowing store-time links in the four-step instructions changes adoption before crediting the feature with call savings. Artifacts: 1. Updated: `2026-12-31`.
- `EXP-CONVERSATION-CAPTURE-20261230` **Spontaneous storage and association over three conversations** - `completed`; Agents retain decisions, corrections and fixes across ordinary requests. An optional store-and-link call reduces separate writes. Decision: Treat combined writes as a convenience. Keep verification and explicit link direction. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-WRITER-GUIDANCE-20261230` **Current writing instructions versus explicit relationship guidance** - `completed`; An extra instruction to preserve explicitly stated relationships improves evidence for indirect questions without hurting direct lookups. Decision: Keep the current instructions. Links in the first result already supplied the support records. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-BLIND-WRITER-20261230` **Blinded writers with explicit and missing subsystem names** - `completed`; A writer can preserve an explicit subsystem assignment and avoid guessing when the mapping is missing. Decision: Keep defaults unchanged. Preserve stated relationships without inferring missing ones. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-CONSTRUCTION-20261230` **Automatic enrichment and authored service links** - `completed`; Enrichment or writer-authored links can recover the graph structure needed for competing service queries. Decision: Keep experimental. Test explicit versus omitted subsystem facts before changing retrieval. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-PATHS-20261230` **Distinguishing competing service owners with membership links** - `completed`; A service’s subsystem membership can disambiguate generic links to two possible responders at fixed context size. Decision: Keep experimental. Check whether ordinary writes provide reliable membership links before investing further. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-GATEWAY-20261230` **Recovering gateway evidence within the original word budget** - `completed`; A wider candidate search for indirect owner questions can recover the linked gateway without displacing evidence on direct lookups. Decision: Keep the selector experimental. Check ambiguous links, access updates and actual client context before a product trial. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-LIFECYCLE90-20261230` **Graph evidence and maintenance across 90 simulated days** - `completed`; Supplying gateway links, discovering semantic neighbors, clustering and decaying old notes improve complete evidence within five results and 100 words. Decision: Keep product defaults and the nightly schedule. Test whether a wider candidate pool recovers the missing gateway record within the same output budget. Use repeated cluster membership as a regression check. Artifacts: 1. Updated: `2026-12-30`.
- `EXP-BRIEFING-FIELD-20261227` **Historical coverage and selective expiry on real briefings** - `completed`; Dated checkpoints can recover earlier evidence. Selective expiry may reduce older briefing results while preserving the original in history. Decision: Keep retention unchanged. Use time windows only with date evidence. Compare reviewed server commits on the frozen slice. Test enabled maintenance, concurrent reads and rollback separately before rollout. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-SELECTIVE-REPLAY-20261227` **Selective briefing expiry and chronological semantic replay** - `completed`; Keeping uncertain briefings current can preserve reader evidence. A cached year of observed and archive-supplemented events can fit the local budget across three rates. Decision: Keep defaults. Test unseen templates with independent review. Separate missing historical sources from ranking differences. Require crash recovery and consistent guarded write gains before enabling batching. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-LOCAL-LIFECYCLE-20261227` **Local lifecycle replay, evidence retention and inference reuse** - `completed`; Expiring briefings after saving linked facts can improve outcome retrieval without sacrificing unique details. Cached work and grouped decay can make annual controls practical. Decision: Keep defaults. Test selective expiry with independent evidence review and history recovery. Limit grouped writes to quiescent lab data. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-DECAY-BATCHING-20261227` **Grouped decay writes on a fixed synthetic graph** - `completed`; Prefetching degrees and batching writes can preserve scores while reducing the cost of a decay pass. Decision: Keep the prototype isolated. Check eligibility, failures, retries, concurrent edits and retrieval parity on more varied graphs before considering a product change. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-LIFECYCLE-PILOT-20261227` **Expiry, durable details and recovery of source briefings** - `completed`; Saving durable facts separately can preserve evidence while expired daily records leave current recall. Decision: Measure extraction quality and history recovery on private, independent restores before changing defaults. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-SELECTIVE-RANK-20261227` **Selective context enrichment and answer reranking** - `completed`; Restoring only relevant dates and speakers can retain useful evidence. Verifier selection between two drafts may improve generated answers without additional refusals. Decision: Keep defaults unchanged. Prior packing remains the reference. Test prompt selection and verifier discrimination on new histories before paying for two drafts. Artifacts: 1. Updated: `2026-12-27`.
- `EXP-AWARE-READER-20261226` **Speaker and time context with answer-level verification** - `completed`; Preserving dialogue headers may improve answers. Scoring the actual draft against visible passages may identify unsupported answers while limiting false abstentions. Decision: Keep defaults unchanged. Retain the prior packer as an experimental reference. Test compact headers and draft ranking on new histories. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-PACKING-ABSTENTION-20261226` **Evidence-preserving context packing and reader-aware abstention** - `completed`; Choosing query-relevant passages can preserve more answers in 512 tokens. A warning when those passages lack support could reduce unsupported answers. Decision: Keep defaults. Test packing on new histories with a stronger reader. Avoid automatic vetoes based on weak span support. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-TRIGGER-READER-20261226` **Confidence trigger, candidate evidence and reader outcomes** - `completed`; A cheap lexical trigger can retain useful retries. Checking only the proposed memory could stop unsupported changes and improve generated answers. Decision: Keep defaults. Test passage selection and explicit reader abstention before more retrieval changes. Use the trigger only in opt-in trials. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-FAST-VERIFY-20261226` **Single-search adaptive recall and independent verification** - `completed`; Reusing ranked candidates can avoid a second search. A separate BERT model could prevent unsupported substitutions. Decision: Keep defaults. Prefer full-window reuse in adaptive trials. Test evidence attributable to the new memory before gating substitutions. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-SEMANTIC-ADAPTIVE-20261226` **Native semantic graph and adaptive recall** - `completed`; A scoped semantic neighbor and one confidence-triggered retry can recover missing evidence without discarding useful direct matches. Decision: Keep opt-in. Test independent verification and cheaper triggers before expanding use. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-SELECTIVE-RECALL-20261226` **Selective graph expansion and evidence-aware abstention** - `completed`; Selective traversal can improve linked evidence coverage and a local answerability check can reject unsupported questions without losing useful results. Decision: Keep both opt-in. Test naturally occurring semantic edges and calibrate abstention on independent conversational examples. Artifacts: 1. Updated: `2026-12-26`.
- `EXP-GATED-FLAG-SWEEP` **Default sweep of off-by-default ranking flags (relevance gate, recency bias, Voyage query input_type)** - `completed`; Some ranking improvements shipped behind off-by-default flags since June are safe and positive enough to become defaults, so users who never read the tech docs get them. Decision: Recommend flipping VOYAGE_INPUT_TYPES default to query (Voyage users). RECALL_RELEVANCE_GATE=0.40 is a low-risk candidate second flip (separately changelogged), not proven by this run; 0.15 is not worth shipping. Do not flip RECALL_RECENCY_BIAS until the temporal-intent trigger stops firing on descriptive 'current' and leaves two-event comparisons alone. Flip one flag at a time. Artifacts: 65. Updated: `2026-11-13`.
- `EXP-ORIGINAL-TEXT-20261111` **Original-text index versus chunk retrieval diagnostic** - `completed`; A separate native original-text index can recover facts lost during summarization without crossing scope or lifecycle boundaries; chunk vectors may improve evidence coverage. Decision: Use explicit legacy trust only in disposable tests; do not infer agent success or production latency. Investigate calibrated abstention and a matched server chunk arm. Artifacts: 1. Updated: `2026-11-11`.
- `EXP-PRECISION-CONTEXT-20261026` **Paired support-label context pruning diagnostic** - `completed`; Removing off-label retrieved context may improve preference answer correctness while preserving all retrieved labeled support. Decision: Keep retrieval unchanged; validate the scorer with privacy-reviewed synthetic regressions and a fresh holdout before the next matched preference-to-answer experiment. Artifacts: 7. Updated: `2026-11-11`.
- `EXP-INLINE-OBSOLETE-20261026` **Suppress obsolete payloads in inline recall relations** - `completed`; Current-state recall must apply lifecycle suppression to inline relation payloads as well as top-level results, while retaining edge provenance and explicit history access. Decision: Focused fix and evidence merged in automem#273 / evals#78. Precision diagnostic reconciled in EXP-PRECISION-CONTEXT-20261026; calibrate scoring before a retrieval change. Keep #270 and broader #31 work parked. Artifacts: 4. Updated: `2026-10-26`.
- `EXP-POSTMERGE-20261022` **Combined post-merge baseline and lifecycle follow-up** - `completed`; Merged embedding, lifecycle, enrichment and tag fixes improve write correctness without introducing retrieval regressions; answer-quality impact requires fresh ingestion. Decision: Baseline complete; inline fix/evidence merged. Precision diagnostic retrospectively reviewed; next calibrate preference scoring. Keep graph comparison, #270, AMB/BEAM refresh, new adapters and architecture parked. Artifacts: 5. Updated: `2026-10-26`.
- `EXP-MATRIX` **Parallel matrix harness for AutoMem config sweeps** - `adopted`; A matrix runner with isolated stacks can compare many endpoints, rulesets, and scenarios without cross-run contamination. Decision: Adopted as infrastructure; no active worktree remains. Artifacts: 12. Updated: `2026-06-17`.
- `EXP-BEAM-RETRIEVAL` **BEAM retrieval proxy harness** - `adopted`; A deterministic retrieval-only BEAM proxy can provide a cheap signal before running expensive judged BEAM. Decision: Use as a cheap preflight, not as the final benchmark claim. Artifacts: 57. Updated: `2026-06-13`.
- `EXP-METADATA` **Server-side metadata signal diagnosis** - `adopted`; Better metadata treatment can improve /recall behavior on real-data probes without changing vectors. Decision: Adopt metadata A/B and vector identity checks as part of server-side recall diagnostics. Artifacts: 37. Updated: `2026-06-11`.
- `EXP-NEG-CONTROL` **Negative-control recall probes** - `adopted`; Negative controls can expose broad overfetch and unsafe recall wins that positive-only scenarios miss. Decision: Adopt as guardrail coverage for recall regression testing. Artifacts: 1. Updated: `2026-06-11`.
- `EXP-ENTITY-REPAIR` **Entity tag repair on real data** - `adopted`; Canonicalizing entity tags and rejecting unsafe metadata updates can improve recall without broad overfetch. Decision: Adopt staged repair evaluation before metadata migrations. Artifacts: 21. Updated: `2026-06-10`.
- `EXP-CURRENT-STATE` **Current-state and temporal recall probes** - `adopted`; Recall should prefer current facts over stale superseded facts when both exist. Decision: Use as a targeted regression harness for temporal validity. Artifacts: 21. Updated: `2026-05-22`.
- `EXP-WRIT` **WRIT adapter diagnostics** - `adopted`; WRIT-style history-aware adapter diagnostics can complement /recall scenario scoring. Decision: Keep as a supplemental benchmark harness, separate from official AutoMem benchmark claims. Artifacts: 42. Updated: `2026-05-22`.
- `EXP-HOOK-REPLAY` **Layer-1 hook replay harness** - `adopted`; Canned hook fixtures can detect capture-quality regressions before they reach production memory. Decision: Adopt as layer-1 regression coverage for ingestion hooks. Artifacts: 1. Updated: `2026-05-03`.
- `EXP-PROD-CLEANUP` **Production corpus stage-1 cleanup** - `adopted`; Noisy memory clusters can be identified and staged for deletion without damaging preserved recall scenarios. Decision: Adopt staged cleanup workflow for raw corpus pruning. Artifacts: 56. Updated: `2026-05-01`.
- `EXP-RULESET-ISO` **Ruleset knob isolation and v2 defaults** - `adopted`; Isolating recall knobs across the same scenarios can attribute quality changes to specific parameters. Decision: Adopt bare_tag_1m_v2 as the recommended local default; treat server-side expand_relations under tag gating as ineffective. Artifacts: 30. Updated: `2026-04-18`.

## Lineage

```mermaid
flowchart LR
  EXP_SELECT_20270102["EXP-SELECT-20270102: Can we shorten a conversation without losing the answer?"]
  EXP_OVERNIGHT_20270102["EXP-OVERNIGHT-20270102: What changed after 13 AutoMem merges?"]
  EXP_LUNA_CONFIDENCE_20270102["EXP-LUNA-CONFIDENCE-20270102: Does confidence help when the classifier actually uses Luna?"]
  EXP_CONFIDENCE_WEIGHT_20270102["EXP-CONFIDENCE-WEIGHT-20270102: Should classification confidence change which memories rank first?"]
  EXP_LUNA_HOLDOUT_20270101["EXP-LUNA-HOLDOUT-20270101: Do better classifications and selective links improve recall on new histories?"]
  EXP_NEUTRAL_RECALL_20270101["EXP-NEUTRAL-RECALL-20270101: Should ordinary questions activate coding preferences?"]
  EXP_MEMOPS_WRITERS_20270101["EXP-MEMOPS-WRITERS-20270101: Do agent-written links help MemOps retrieval?"]
  EXP_MEMOPS_20270101["EXP-MEMOPS-20270101: Does weighting stored relevance improve MemOps retrieval?"]
  EXP_EQUAL_SCORES_20270101["EXP-EQUAL-SCORES-20270101: Grouped equal scores in the annual decay replay"]
  EXP_REVISED_ASSOCIATIONS_20261231["EXP-REVISED-ASSOCIATIONS-20261231: Do explicit instructions to link decisions to services help readers?"]
  EXP_THREE_WAY_20261231["EXP-THREE-WAY-20261231: Do agents adopt inline links across conversations?"]
  EXP_CONVERSATION_CAPTURE_20261230["EXP-CONVERSATION-CAPTURE-20261230: Spontaneous storage and association over three conversations"]
  EXP_WRITER_GUIDANCE_20261230["EXP-WRITER-GUIDANCE-20261230: Current writing instructions versus explicit relationship guidance"]
  EXP_BLIND_WRITER_20261230["EXP-BLIND-WRITER-20261230: Blinded writers with explicit and missing subsystem names"]
  EXP_CONSTRUCTION_20261230["EXP-CONSTRUCTION-20261230: Automatic enrichment and authored service links"]
  EXP_PATHS_20261230["EXP-PATHS-20261230: Distinguishing competing service owners with membership links"]
  EXP_GATEWAY_20261230["EXP-GATEWAY-20261230: Recovering gateway evidence within the original word budget"]
  EXP_LIFECYCLE90_20261230["EXP-LIFECYCLE90-20261230: Graph evidence and maintenance across 90 simulated days"]
  EXP_BRIEFING_FIELD_20261227["EXP-BRIEFING-FIELD-20261227: Historical coverage and selective expiry on real briefings"]
  EXP_SELECTIVE_REPLAY_20261227["EXP-SELECTIVE-REPLAY-20261227: Selective briefing expiry and chronological semantic replay"]
  EXP_LOCAL_LIFECYCLE_20261227["EXP-LOCAL-LIFECYCLE-20261227: Local lifecycle replay, evidence retention and inference reuse"]
  EXP_DECAY_BATCHING_20261227["EXP-DECAY-BATCHING-20261227: Grouped decay writes on a fixed synthetic graph"]
  EXP_LIFECYCLE_PILOT_20261227["EXP-LIFECYCLE-PILOT-20261227: Expiry, durable details and recovery of source briefings"]
  EXP_SELECTIVE_RANK_20261227["EXP-SELECTIVE-RANK-20261227: Selective context enrichment and answer reranking"]
  EXP_AWARE_READER_20261226["EXP-AWARE-READER-20261226: Speaker and time context with answer-level verification"]
  EXP_PACKING_ABSTENTION_20261226["EXP-PACKING-ABSTENTION-20261226: Evidence-preserving context packing and reader-aware abstention"]
  EXP_TRIGGER_READER_20261226["EXP-TRIGGER-READER-20261226: Confidence trigger, candidate evidence and reader outcomes"]
  EXP_FAST_VERIFY_20261226["EXP-FAST-VERIFY-20261226: Single-search adaptive recall and independent verification"]
  EXP_SEMANTIC_ADAPTIVE_20261226["EXP-SEMANTIC-ADAPTIVE-20261226: Native semantic graph and adaptive recall"]
  EXP_SELECTIVE_RECALL_20261226["EXP-SELECTIVE-RECALL-20261226: Selective graph expansion and evidence-aware abstention"]
  EXP_GATED_FLAG_SWEEP["EXP-GATED-FLAG-SWEEP: Default sweep of off-by-default ranking flags (relevance gate, recency bias, Voyage query input_type)"]
  EXP_PR289_VOYAGE_INPUT_TYPES["EXP-PR289-VOYAGE-INPUT-TYPES: PR #289 Voyage input_type roles (VOYAGE_INPUT_TYPES off vs query)"]
  EXP_GRAPH_VALUE_20261111["EXP-GRAPH-VALUE-20261111: Controlled graph expansion and scope diagnostic"]
  EXP_ORIGINAL_TEXT_20261111["EXP-ORIGINAL-TEXT-20261111: Original-text index versus chunk retrieval diagnostic"]
  EXP_EVOMEMBENCH["EXP-EVOMEMBENCH: EvoMemBench self-evolving memory: adapter feasibility and CrossEp-Know smoke plan"]
  EXP_MEME["EXP-MEME: MEME multi-entity and evolving memory: Cascade/Absence/Deletion adapter plan"]
  EXP_PRECISION_CONTEXT_20261026["EXP-PRECISION-CONTEXT-20261026: Paired support-label context pruning diagnostic"]
  EXP_INLINE_OBSOLETE_20261026["EXP-INLINE-OBSOLETE-20261026: Suppress obsolete payloads in inline recall relations"]
  EXP_POSTMERGE_20261022["EXP-POSTMERGE-20261022: Combined post-merge baseline and lifecycle follow-up"]
  EXP_AMB["EXP-AMB: Agent Memory Benchmark adapter and submission"]
  EXP_MATRIX["EXP-MATRIX: Parallel matrix harness for AutoMem config sweeps"]
  EXP_BEAM_JUDGED["EXP-BEAM-JUDGED: Native judged BEAM harness"]
  EXP_BEAM_RETRIEVAL["EXP-BEAM-RETRIEVAL: BEAM retrieval proxy harness"]
  EXP_BEAM_SHIM["EXP-BEAM-SHIM: BEAM mem0-shim harness"]
  EXP_RULESET_ISO["EXP-RULESET-ISO: Ruleset knob isolation and v2 defaults"]
  EXP_PROD_CLEANUP["EXP-PROD-CLEANUP: Production corpus stage-1 cleanup"]
  EXP_HOOK_REPLAY["EXP-HOOK-REPLAY: Layer-1 hook replay harness"]
  EXP_CURRENT_STATE["EXP-CURRENT-STATE: Current-state and temporal recall probes"]
  EXP_ENTITY_REPAIR["EXP-ENTITY-REPAIR: Entity tag repair on real data"]
  EXP_METADATA["EXP-METADATA: Server-side metadata signal diagnosis"]
  EXP_NEG_CONTROL["EXP-NEG-CONTROL: Negative-control recall probes"]
  EXP_WRIT["EXP-WRIT: WRIT adapter diagnostics"]
  EXP_MATURATION["EXP-MATURATION: Memory maturation evaluation concept"]
  EXP_ORPHAN_FAMA_MEMORA_RELCHAIN["EXP-ORPHAN-FAMA-MEMORA-RELCHAIN: Undocumented FAMA, Memora, and relation-chain result clusters"]
  EXP_SELECT_20270102 --> EXP_OVERNIGHT_20270102
  EXP_OVERNIGHT_20270102 --> EXP_LUNA_CONFIDENCE_20270102
  EXP_OVERNIGHT_20270102 --> EXP_CONFIDENCE_WEIGHT_20270102
  EXP_OVERNIGHT_20270102 --> EXP_NEUTRAL_RECALL_20270101
  EXP_OVERNIGHT_20270102 --> EXP_LIFECYCLE90_20261230
  EXP_OVERNIGHT_20270102 --> EXP_BEAM_RETRIEVAL
  EXP_LUNA_CONFIDENCE_20270102 --> EXP_CONFIDENCE_WEIGHT_20270102
  EXP_LUNA_CONFIDENCE_20270102 --> EXP_LUNA_HOLDOUT_20270101
  EXP_LUNA_CONFIDENCE_20270102 --> EXP_MEMOPS_WRITERS_20270101
  EXP_CONFIDENCE_WEIGHT_20270102 --> EXP_LUNA_HOLDOUT_20270101
  EXP_CONFIDENCE_WEIGHT_20270102 --> EXP_LIFECYCLE90_20261230
  EXP_LUNA_HOLDOUT_20270101 --> EXP_NEUTRAL_RECALL_20270101
  EXP_LUNA_HOLDOUT_20270101 --> EXP_MEMOPS_WRITERS_20270101
  EXP_NEUTRAL_RECALL_20270101 --> EXP_MEMOPS_WRITERS_20270101
  EXP_MEMOPS_WRITERS_20270101 --> EXP_MEMOPS_20270101
  EXP_MEMOPS_20270101 --> EXP_LIFECYCLE90_20261230
  EXP_EQUAL_SCORES_20270101 --> EXP_DECAY_BATCHING_20261227
  EXP_REVISED_ASSOCIATIONS_20261231 --> EXP_THREE_WAY_20261231
  EXP_REVISED_ASSOCIATIONS_20261231 --> EXP_CONVERSATION_CAPTURE_20261230
  EXP_THREE_WAY_20261231 --> EXP_CONVERSATION_CAPTURE_20261230
  EXP_THREE_WAY_20261231 --> EXP_WRITER_GUIDANCE_20261230
  EXP_CONVERSATION_CAPTURE_20261230 --> EXP_WRITER_GUIDANCE_20261230
  EXP_WRITER_GUIDANCE_20261230 --> EXP_BLIND_WRITER_20261230
  EXP_BLIND_WRITER_20261230 --> EXP_CONSTRUCTION_20261230
  EXP_CONSTRUCTION_20261230 --> EXP_PATHS_20261230
  EXP_PATHS_20261230 --> EXP_GATEWAY_20261230
  EXP_GATEWAY_20261230 --> EXP_LIFECYCLE90_20261230
  EXP_LIFECYCLE90_20261230 --> EXP_LOCAL_LIFECYCLE_20261227
  EXP_LIFECYCLE90_20261230 --> EXP_SELECTIVE_RECALL_20261226
  EXP_LIFECYCLE90_20261230 --> EXP_SEMANTIC_ADAPTIVE_20261226
  EXP_BRIEFING_FIELD_20261227 --> EXP_SELECTIVE_REPLAY_20261227
  EXP_BRIEFING_FIELD_20261227 --> EXP_DECAY_BATCHING_20261227
  EXP_SELECTIVE_REPLAY_20261227 --> EXP_LOCAL_LIFECYCLE_20261227
  EXP_SELECTIVE_REPLAY_20261227 --> EXP_DECAY_BATCHING_20261227
  EXP_LOCAL_LIFECYCLE_20261227 --> EXP_LIFECYCLE_PILOT_20261227
  EXP_LOCAL_LIFECYCLE_20261227 --> EXP_DECAY_BATCHING_20261227
  EXP_DECAY_BATCHING_20261227 --> EXP_LIFECYCLE_PILOT_20261227
  EXP_LIFECYCLE_PILOT_20261227 --> EXP_SELECTIVE_RANK_20261227
  EXP_SELECTIVE_RANK_20261227 --> EXP_AWARE_READER_20261226
  EXP_AWARE_READER_20261226 --> EXP_PACKING_ABSTENTION_20261226
  EXP_PACKING_ABSTENTION_20261226 --> EXP_TRIGGER_READER_20261226
  EXP_TRIGGER_READER_20261226 --> EXP_FAST_VERIFY_20261226
  EXP_TRIGGER_READER_20261226 --> EXP_SEMANTIC_ADAPTIVE_20261226
  EXP_FAST_VERIFY_20261226 --> EXP_SEMANTIC_ADAPTIVE_20261226
  EXP_SEMANTIC_ADAPTIVE_20261226 --> EXP_SELECTIVE_RECALL_20261226
  EXP_SEMANTIC_ADAPTIVE_20261226 --> EXP_GRAPH_VALUE_20261111
  EXP_SEMANTIC_ADAPTIVE_20261226 --> EXP_NEG_CONTROL
  EXP_SELECTIVE_RECALL_20261226 --> EXP_GRAPH_VALUE_20261111
  EXP_SELECTIVE_RECALL_20261226 --> EXP_NEG_CONTROL
  EXP_SELECTIVE_RECALL_20261226 --> EXP_ORIGINAL_TEXT_20261111
  EXP_GATED_FLAG_SWEEP --> EXP_PR289_VOYAGE_INPUT_TYPES
  EXP_GATED_FLAG_SWEEP --> EXP_BEAM_RETRIEVAL
  EXP_GATED_FLAG_SWEEP --> EXP_RULESET_ISO
  EXP_GATED_FLAG_SWEEP --> EXP_ORPHAN_FAMA_MEMORA_RELCHAIN
  EXP_PR289_VOYAGE_INPUT_TYPES --> EXP_GATED_FLAG_SWEEP
  EXP_PR289_VOYAGE_INPUT_TYPES --> EXP_BEAM_RETRIEVAL
  EXP_PR289_VOYAGE_INPUT_TYPES --> EXP_RULESET_ISO
  EXP_GRAPH_VALUE_20261111 --> EXP_ORIGINAL_TEXT_20261111
  EXP_GRAPH_VALUE_20261111 --> EXP_NEG_CONTROL
  EXP_GRAPH_VALUE_20261111 --> EXP_CURRENT_STATE
  EXP_ORIGINAL_TEXT_20261111 --> EXP_NEG_CONTROL
  EXP_ORIGINAL_TEXT_20261111 --> EXP_CURRENT_STATE
  EXP_EVOMEMBENCH --> EXP_MEME
  EXP_MEME --> EXP_CURRENT_STATE
  EXP_MEME --> EXP_MATURATION
  EXP_PRECISION_CONTEXT_20261026 --> EXP_POSTMERGE_20261022
  EXP_PRECISION_CONTEXT_20261026 --> EXP_INLINE_OBSOLETE_20261026
  EXP_INLINE_OBSOLETE_20261026 --> EXP_POSTMERGE_20261022
  EXP_INLINE_OBSOLETE_20261026 --> EXP_CURRENT_STATE
  EXP_POSTMERGE_20261022 --> EXP_CURRENT_STATE
  EXP_POSTMERGE_20261022 --> EXP_NEG_CONTROL
  EXP_POSTMERGE_20261022 --> EXP_AMB
  EXP_POSTMERGE_20261022 --> EXP_BEAM_JUDGED
  EXP_AMB --> EXP_BEAM_JUDGED
  EXP_MATRIX --> EXP_RULESET_ISO
  EXP_BEAM_JUDGED --> EXP_BEAM_RETRIEVAL
  EXP_BEAM_JUDGED --> EXP_AMB
  EXP_BEAM_RETRIEVAL --> EXP_BEAM_SHIM
  EXP_BEAM_RETRIEVAL --> EXP_BEAM_JUDGED
  EXP_BEAM_SHIM --> EXP_BEAM_RETRIEVAL
  EXP_RULESET_ISO --> EXP_PROD_CLEANUP
  EXP_RULESET_ISO --> EXP_MATRIX
  EXP_PROD_CLEANUP --> EXP_RULESET_ISO
  EXP_PROD_CLEANUP --> EXP_METADATA
  EXP_HOOK_REPLAY --> EXP_PROD_CLEANUP
  EXP_CURRENT_STATE --> EXP_NEG_CONTROL
  EXP_ENTITY_REPAIR --> EXP_METADATA
  EXP_METADATA --> EXP_ENTITY_REPAIR
  EXP_METADATA --> EXP_NEG_CONTROL
  EXP_NEG_CONTROL --> EXP_METADATA
  EXP_NEG_CONTROL --> EXP_CURRENT_STATE
  EXP_WRIT --> EXP_AMB
  EXP_MATURATION --> EXP_RULESET_ISO
  EXP_ORPHAN_FAMA_MEMORA_RELCHAIN --> EXP_METADATA
```

## In Progress / Needs Decision

- `EXP-GRAPH-VALUE-20261111`: Complete isolated no-judge mini/full benchmarks and record comparisons; independently review scope and limit PRs. Do not infer agent success or general graph value from the combined synthetic replay. (branch: `test/graph-value-probe`, worktree: `../automem-evals.worktrees/graph-value-probe`).
- `EXP-EVOMEMBENCH`: Track in issue #90 at medium-low priority: runners/evomembench/ adapter plus a 17-episode CrossEp-Know wiring smoke on a local AutoMem endpoint after an owner-approved cap and a spend-guard path. No vendoring of upstream code or data. InEp-Know FactConsolidation adapter is a separate follow-up. (branch: `agent/kernel-worker/c49de4c4`, worktree: `.worktrees/agent-kernel-worker-c49de4c4`).
- `EXP-MEME`: Track adapter work in the MEME issue (pending filing); no paid run until the spend guard supports the paper's models or a non-comparable column is chosen, and the owner approves a cap. Publish per-task accuracy with answerer/judge/cost disclosure only after actual AutoMem runs. (branch: `agent/kernel-worker/4a5dd6bc`, worktree: `.worktrees/agent-kernel-worker-4a5dd6bc`).

## Worktree & Branch Reconciliation

- `main` at `/Users/jgarturo/Projects/OpenAI/automem-evals` - `primary`; no PR; dirty entries: `1`; keep/review.
- `docs/postmerge-baseline-index` at `/Users/jgarturo/.codex/worktrees/postmerge-baseline/automem-evals` - `merged`; PR #73 `MERGED`; dirty entries: `1`; cleanup candidate.
- `test/paid-baseline-budget` at `/Users/jgarturo/.codex/worktrees/postmerge-budget-review/automem-evals` - `merged`; PR #71 `MERGED`; dirty entries: `0`; cleanup candidate.
- `feat/amb-adapter` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/amb-adapter` - `in-flight`; no PR; dirty entries: `7`; keep/review.
- `feat/aml-cycle2-adapter` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/aml-cycle2-adapter` - `open-pr`; PR #29 `OPEN`; dirty entries: `0`; keep/review.
- `feat/experiment-registry` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/experiment-registry` - `merged`; PR #20 `MERGED`; dirty entries: `0`; cleanup candidate.
- `test/inline-obsolete-baseline` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/inline-obsolete-baseline` - `merged`; PR #78 `MERGED`; dirty entries: `0`; cleanup candidate.
- `feat/mem2actbench-pilot` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/mem2actbench-pilot` - `open-pr`; PR #34 `OPEN`; dirty entries: `0`; keep/review.
- `feat/memorycd-adapter` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/memorycd-adapter` - `open-pr`; PR #35 `OPEN`; dirty entries: `0`; keep/review.
- `feat/memorycd-automem-adapter` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/memorycd-automem-adapter` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `test/precision-context-ablation` at `/Users/jgarturo/Projects/OpenAI/automem-evals.worktrees/precision-context-ablation` - `open-pr`; PR #82 `OPEN`; dirty entries: `18`; keep/review.
- `agent/kernel-worker/01f6c283` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-01f6c283` - `open-pr`; PR #80 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/082439ff` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-082439ff` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/2fa9b7a0` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-2fa9b7a0` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/328d6b09` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-328d6b09` - `open-pr`; PR #70 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/33c1eade` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-33c1eade` - `in-flight`; PR #40 `CLOSED`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/34f6a055` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-34f6a055` - `open-pr`; PR #75 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/36a58aae` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-36a58aae` - `open-pr`; PR #56 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/48e22593` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-48e22593` - `open-pr`; PR #68 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/4edda3e0` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-4edda3e0` - `merged`; PR #42 `MERGED`; dirty entries: `0`; cleanup candidate.
- `agent/kernel-worker/53c29f42` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-53c29f42` - `open-pr`; PR #79 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/5d7d2e96` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-5d7d2e96` - `open-pr`; PR #55 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/5d85ec21` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-5d85ec21` - `in-flight`; PR #41 `CLOSED`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/5e36f253` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-5e36f253` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/66975d0c` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-66975d0c` - `open-pr`; PR #59 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/6937fb10` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-6937fb10` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/6f5d2e77` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-6f5d2e77` - `open-pr`; PR #81 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/7271d230` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-7271d230` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/7b268a6f` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-7b268a6f` - `open-pr`; PR #77 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/8329d251` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-8329d251` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/92ebad9f` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-92ebad9f` - `open-pr`; PR #66 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/9398bea5` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-9398bea5` - `in-flight`; PR #36 `CLOSED`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/9c74a3e8` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-9c74a3e8` - `open-pr`; PR #69 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/a5b095e4` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-a5b095e4` - `open-pr`; PR #60 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/a5ddec0a` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-a5ddec0a` - `merged`; PR #58 `MERGED`; dirty entries: `0`; cleanup candidate.
- `agent/kernel-worker/b05bc304` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-b05bc304` - `open-pr`; PR #61 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/b8927603` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-b8927603` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/b8eb5888` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-b8eb5888` - `in-flight`; no PR; dirty entries: `0`; keep/review.
- `agent/kernel-worker/cf3bbbef` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-cf3bbbef` - `open-pr`; PR #52 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/d228f052` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-d228f052` - `in-flight`; PR #37 `CLOSED`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/da882528` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-da882528` - `open-pr`; PR #63 `OPEN`; dirty entries: `0`; keep/review.
- `agent/kernel-worker/f5dc6287` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/agent-kernel-worker-f5dc6287` - `open-pr`; PR #49 `OPEN`; dirty entries: `0`; keep/review.
- `feat/memora-fama-eval` at `/Users/jgarturo/Projects/OpenAI/automem-evals/.worktrees/memora-fama-eval` - `in-flight`; no PR; dirty entries: `2`; keep/review.

Registry worktree refs that are not currently present:
- `EXP-MATRIX` expected `../automem-evals.worktrees/matrix-harness` for branch `feat/matrix-parallel-harness`.

## Benchmark Scores

Full interactive view: `docs/experiments/scoreboard.html` (open in a browser).

- `amb` BEAM-100K: `67.4% (spread 1.6pp, ×3/3)` (n=1120, recall 230 ms, 3843 tok).
- `amb` BEAM-10M: pending (`missing`, n=0).
- `amb` BEAM-1M: pending (`missing`, n=0).
- `amb` BEAM-500K: pending (`missing`, n=0).
- `amb` LoCoMo: `85.1% ± 1.8` (n=1540, recall 132 ms, 4768 tok).
- `amb` LongMemEval: pending (`missing`, n=0).
- `amb` PersonaMem: `76.1% ± 3.4` (n=589, recall 202 ms, 2588 tok).
- `beam-judged` 100K answerer `gpt-5`: latest `70.25%` (run `20260616-042452-1d46f08a`, 400 q).
- `beam-judged` 100K answerer `gpt-5-mini`: latest `0.0%` (run `20260617-121558-6099fa33`, 2 q).
- `beam-judged` 1M answerer `gpt-5-mini`: latest `70.0%` (run `20260616-221846-26f5f74b`, 20 q).

## Undocumented Runs

- `data/results/20260501-122106-prod-stage1-dry-run.md` - `artifact`; Production Stage 1 Cleanup Dry-Run
- `data/results/20260501-173242-graph-diagnostics.md` - `artifact`; Local AutoMem graph diagnostics - 2026-05-01T17:32:42
- `data/sweep_runs/20260501-062019-mirror8011-cleanup/dry2-sweep-memory-cache/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-062019-mirror8011-cleanup/dry2-sweep-session-milestone/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-062019-mirror8011-cleanup/exec-sweep-memory-cache/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-093734-recall-compare-localhost-8011-vs-localhost-8011/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-093827-recall-compare-localhost-8011-vs-localhost-8011/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-173242-graph-diagnostics/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-local-dry-memory-cache/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-local-dry-session-milestone/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260501-local-exec-memory-cache/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-162441/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-162501/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-162514/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-165450/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-170328/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-170942/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-173839/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260606-175951/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-diagnostics-refresh-post-migration/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-local-loop-v7-sync-only/recall-compare-retry/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-local-loop-v8-reject-only/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/20260609-entity-repair-skip-restore-after-qdrant-retrieve-retry-sync-only/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/20260609-entity-repair-strict-after-api-restart/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-strict-after-baseline-qdrant-sync/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-strict-after-score-change/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260609-entity-repair-strict-gate-check/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260611-211703-recall-compare-localhost-8121-vs-localhost-8122/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/20260611-212035-recall-compare-localhost-8121-vs-localhost-8122/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/entity-repair-20260606/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/prod-rollout-20260610/canonicalize-v1/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-20260610/canonicalize-v2-executed/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-20260610/probes-post-repair/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-20260610/probes-pre-repair/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-20260610/reject-only-v3/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-20260610/reject-only-v4-executed/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-rehearsal-20260610-canonicalize-safe/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/prod-rollout-rehearsal-20260610-post-migration/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/prod-rollout-rehearsal-20260610-post-migration/recall-compare-post-migration/summary.json` - `summary-json`; summary-json
- `data/sweep_runs/prod-rollout-rehearsal-20260610-reject-only/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `data/sweep_runs/prod-rollout-rehearsal-20260610-sync-only/recall-compare/summary.json` - `recall-endpoint-comparison`; recall-endpoint-comparison
- `docs/session_20260423_failure_modes.md` - `session-note`; Session 2026-04-23 — V1 failure-mode forensics
- `docs/session_20260423_overnight_insights.md` - `session-note`; Session 2026-04-23 — Overnight insights: V1 vs V2 on BEAM 100K
- `docs/session_20260423_overnight_strategy.md` - `session-note`; Session 2026-04-23 — Overnight strategy (apples-to-apples)
- `docs/eval/atma-ltp.md` - `eval-doc`; A-TMA / LTP — state-aware ghost-memory evaluation
- `docs/eval/paid-budget.md` - `eval-doc`; Capped benchmark API calls
