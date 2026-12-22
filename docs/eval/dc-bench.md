# DC-Bench — decision-critical memory: adapter feasibility and scoring matrix

Track: [#112](https://github.com/verygoodplugins/automem-evals/issues/112); its body carries the acceptance checklist. Server-side questions: [verygoodplugins/automem#313](https://github.com/verygoodplugins/automem/issues/313) (questions only, no code). Secondary leads in this doc: DejaVuBench and Beyond Recall. Related: [#54](https://github.com/verygoodplugins/automem-evals/issues/54) (LongMemEval-V2), [#74](https://github.com/verygoodplugins/automem-evals/issues/74) (FEB-30 store-state), [#102](https://github.com/verygoodplugins/automem-evals/issues/102) / [#103](https://github.com/verygoodplugins/automem-evals/pull/103) (mempoison, loopback adapter pattern).

**Desk review only. Nothing was run against AutoMem, no upstream benchmark code was executed, and no model credits were spent.** Every number below is either **paper-reported**, read from files committed upstream, or computed here from the released `dc_bench_pairs.jsonl` overview. **None is an AutoMem score.** Checked 2026-12-22.

## Source and availability (DC-Bench)

| Artifact | Pin / availability |
| --- | --- |
| [Paper](https://arxiv.org/abs/2612.01503) | "DC-Bench: Does Agent Memory Keep What Decisions Depend On?", cs.AI, 7 authors (Oks, Li, Lin, Pendharkar, Karlinsky, Darrell, Herzig). v1 only, 2026-12-01 10:42 UTC. No venue in the arXiv comment (preprint). arXiv licence: non-exclusive distribution. v1 PDF sha256 `de71b96bffd1ef8d…` (first 16 hex chars; full hash to be recorded by the preflight). |
| [Code `dc-bench-memory/dc-bench`](https://github.com/dc-bench-memory/dc-bench/tree/ccd5fca193e3a46cee8efc6b01b6244ac179dd36) | Pinned at `ccd5fca193e3a46cee8efc6b01b6244ac179dd36` (2026-12-02, README links). Two commits: `0d3789ce…` (2026-10-21, generator, harness, memory methods, table scripts) and the pin. **MIT** (GitHub `license.spdx_id` and `LICENSE` text agree). Public, 1 star, org created 2026-12-01. Layout: `run_eval.py`, `web/` (five web domains), `modalities/` (desktop, mobile, tool use), `analysis/`. Paper, project page, repo and dataset link to each other. |
| [Data `dc-bench-memory/dc-bench` on HF](https://huggingface.co/datasets/dc-bench-memory/dc-bench/tree/52512929c51b722a80d0b452dd6af67c07d3f8c7) | Revision `52512929c51b722a80d0b452dd6af67c07d3f8c7` (2026-12-10), ungated, **CC BY 4.0**, tagged `arxiv:2612.01503`. `dc_bench_pairs.jsonl` is the readable overview: 850,552 bytes, sha256 `60195c2cabba0677ee851d21334950dc774d90ba99efe87d4129b6ddb16e735a`, 800 rows (downloaded and parsed here, not executed). Per-domain directories hold the prompt files, `pages`, `trajectories`, screenshots and every scored output behind the paper's tables. |
| Upstream issues (2026-12-22) | #1 and #3 (ReSum baseline drops the previous summary on repeated compaction; the README ships both `resum` and `resum_fixed`) and #2 (**open request for a pip-installable harness to evaluate a new memory method**). The adapter hook is therefore file-based today and may move. Pin the commit. |
| Third-party / canary | The dataset card and repo carry a training-data canary string. Do not commit benchmark data, and do not copy the canary into this repo. Product photographs on the web domains are Wikimedia Commons under mixed licences (`images/CREDITS.md`); they are not needed for a text-prompt adapter. |

Licence status: **code MIT and data CC BY 4.0, both explicit.** Unlike #90 (EvoMemBench, no grant) there is no licence blocker. Repo rule still applies (as in #54/#90): commit no upstream code or data, fetch by pinned commit/revision at run time and verify the SHA-256 above. The prompt files are tens of MB per domain (railplan `_arms.jsonl` alone is 15.9 MB), so vendoring would be impractical anyway.

## Dedupe (2026-12-22)

All-state issue and PR searches in this repo for `DC-Bench`, `DCBench`, `DejaVu`, `DC-Ledger`, `PolicyDesk`, `APIArch`, `decision continuity`, `trajectory pair` and the three arXiv IDs found **no tracker**. A `Beyond Recall` search returned #43 and #56, but neither body nor comments contains the phrase (word-level matches only). `verygoodplugins/automem` has none either. Nearest existing tracks, **not folded**:

| Track | Axis there | Why DC-Bench is distinct |
| --- | --- | --- |
| #54 LongMemEval-V2 (closed, feasibility only) | 451 questions over web-agent histories up to ~115M tokens; question answering about the history | DC-Bench is a controlled **counterfactual pair**: same task, same current observation, one earlier fact or action outcome changed, so the correct action must change. A default answer scores 0. Histories are short (14 to 174 steps, mean 50.7), so there is no scale or multimodal-provenance problem. |
| #73 (merged dashboard refresh that carries the AMB summary; AMB itself is PRs #20/#21) | LoCoMo / LongMemEval / BEAM style conversational recall | Different workload: UI and tool trajectories, scored by action choice. |
| #74 FEB-30 (closed, release blocked) | Intrinsic store state after each write (create, update, reinforce, supersede) | DC-Bench scores *use*, not store state. Its write-time edge audit (below) borrows #74's idea as a **secondary diagnostic only**, with no gold labels driving writes. |
| #102 / #103 mempoison | Adversarial origin laundering | Different threat. Only the **adapter safety pattern** is reused: loopback IP only, no redirects, no inherited proxies, isolated run tag, manifest-only cleanup. |

## What DC-Bench measures

Each of 800 test cases is a pair of recorded agent histories with the same task, current observation and action set, differing in one earlier observation or action outcome, so they need different next actions. 8 synthetic domains (5 web, plus desktop, mobile, tool use; 100 pairs each), four change types (`misclick`, `fail`, `omit`, `fact`; 200 each) and four recall-distance bands (1-4: 205, 5-9: 206, 10-19: 214, 20+: 175 pairs, computed from the pairs file).

- **L1, recoverability:** a **fixed reader** (paper: `Qwen/Qwen3.5-9B`, revision `c2022362`) answers a question about the changed information from the memory only.
- **L2, decision use:** a **fixed agent policy** (paper: `cyankiwi/Qwen3.8-27B-AWQ-INT4`, revision `6e134bae`, also the memory writer) picks the next action from the memory.
- **Paired accuracy:** a pair counts only if both histories are correct, so ignoring history scores 0 at L2.

Both models are served by vLLM at temperature 0 with reasoning, `--max-model-len 131072`. Scoring is offline on the released prompt files with no live environment. `analysis/` recomputes every paper table from the released outputs without a GPU.

Paper-reported paired accuracy (%, Table 2, 800 pairs; **not AutoMem**): full history L1 76.0 / L2 41.7; recent 6k steps 46.8 / 18.9; ReSum 42.6 / 14.0; ACON 53.9 / 23.1; Magentic-One 54.2 / 27.9; MemGPT 57.5 / 26.4; Mem0 28.0 / 8.1; **DC-Ledger 64.6 / 37.5** (the paper's training-free in-context method). The abstract's "best existing 57.5 / 27.9" is two different methods. BM25 and dense appear in the paper's Figure 2 and are not transcribed here.

## Mapping to AutoMem

| DC-Bench element | AutoMem surface | What is and is not measured |
| --- | --- | --- |
| Step store (history to memory) | `POST /memory`, one memory per step (action plus the page it produced), caller `tags`, caller `t_valid` | Writing is model-free on our side. Server enrichment and embedding depend on the stack's provider config and are recorded per run |
| Query (task plus current page, never the question or options) | `GET /recall` with `query`, exact tag filter, `limit=5` | Matches upstream `retrieval.py` (chunk = one step, top-k 5, rebuilt per arm). The invariant is asserted in code upstream; the adapter must assert it too |
| **L1** recoverability | Is the changed information in the recalled context handed to the fixed reader | Needs the reader model. A **no-reader proxy** is possible: `evidence_hit@5`, whether the step at `differs_at_step` is among the top-5 recalled ids. It is a necessary condition, never reported as L1. For `omit`/`fail` arms the changed information can be an absence, so the proxy is `not_applicable` there, not a miss; verify per type in upstream `cases.py` before scoring |
| **L2** decision use | Same recalled context handed to the fixed agent | Needs the agent model. The paper shows methods with similar L1 diverge at L2 (ACON 53.9 vs Magentic-One 54.2 at L1, 23.1 vs 27.9 at L2), so L1 alone does not predict L2 |
| Write-time edge quality (**secondary, AutoMem-side, not a DC-Bench metric**) | `t_valid`, `t_invalid`, `INVALIDATED_BY`, `EVOLVED_INTO`, `PRECEDED_BY`, `SIMILAR_TO` | Audited after writing, from stored nodes and edges. See below |

### Write-time edges: static read of `automem` (not measured)

Read at `main` `ed960c68` (0.16.3, 2026-11-08) and `develop` `70d3c96` (2026-12-18); the findings agree.

- `POST /memory` accepts `t_valid` / `t_invalid` (and `PATCH` does). **`POST /memory/batch` does not**: it sets `t_valid = created_at` and `t_invalid = None` ("use POST /memory for full support", `automem/api/memory.py` near L1307). Per-step ordered ingestion therefore uses single `POST /memory`.
- `INVALIDATED_BY` and `EVOLVED_INTO` are **consumed** (recall suppression in `automem/api/recall.py`, identity synthesis) but no server path in `automem/` writes them from content. Tests create them with explicit `POST /associate`. The write-time dedup gate in automem#87 is closed and no `automem/dedup.py` exists on `develop` (only `consolidation/entity_dedup.py`). **Expectation to test, not a result:** a no-gold write stream yields zero `INVALIDATED_BY` / `EVOLVED_INTO` and no `t_invalid`.
- The enrichment path auto-creates `PRECEDED_BY` and `SIMILAR_TO`. `find_temporal_relationships` matches **any** `Memory` older than the new one and **newer than a cutoff** (`temporal_cutoff()`, now minus 7 days on the wall clock), with no tag scope in the Cypher read. The `SIMILAR_TO` neighbour search is a Qdrant `client.search`; no tag filter appeared in the lines read.
- `/recall` defaults are `tag_mode=any` and `tag_match=prefix`. A prefix match on `dcbench:run1:arm-1` also matches `…arm-10`.

Consequences for the adapter (all arm-isolation, the main validity risk, as upstream says: "an index shared between them would leak one into the other"). The two arms of a pair share most of their history, so cross-arm contamination looks like a perfect hit:

1. Exact tag match only, with terminated arm tags. Assert every recalled id is in that arm's write manifest; any foreign id fails the run instead of being scored.
2. Headline arm runs **without** relation expansion and ignores `relations[]` content. A labelled variant may turn it on.
3. Synthetic step timestamps matter. Narrative-clock timestamps older than 7 days produce no `PRECEDED_BY` edges at all; "now-ish" timestamps produce cross-arm ones. Record which is used, and audit edges either way.
4. One dedicated stack per run (not per arm); never reset a stack that holds other data.

## Adapter plan (Add/Search over HTTP)

Scope: `runners/dcbench/`, stdlib only, no model call in the adapter. It replaces the BM25/dense `search()` in upstream `retrieval.py` and writes the same `<prefix>_automem_{pairs,arms,probes}.jsonl` prompt files that upstream `run_v3.py` scores. Upstream says: "To add your own method, write `<prefix>_<method>_{pairs,arms,probes}.jsonl` in the same format as an existing method's files." Upstream issue #2 suggests that interface may change, so pin the commit.

- **Transport (loopback-safe, as #74/#103):** HTTP to a loopback IP literal only (no hostname), refuse redirects, ignore inherited proxy variables, token from the environment, never logged.
- **Isolation:** run id plus arm id in the tag, exact match, manifest of written ids, cleanup limited to the manifest. Report server-created residue (entity, meta nodes, edges) separately rather than deleting it.
- **No gold in writes:** write only the step list from `<d>_release_mem.jsonl`. Never write `differs_at_step`, answers, or L1/L2 labels.
- **Scale:** 800 pairs = 1,600 histories = **81,074 steps** (mean 50.7, min 14, max 174; computed from the pairs file) = about 81k single `POST /memory` calls for the full benchmark. A 16-arm wiring smoke (one pair per domain) is about 800 writes.
- **Phases:** P0 offline preflight (pins, hashes, structural parse; exits non-zero when blocked and records null scores). P1 wiring smoke on a local stack with local embeddings: evidence coverage, leak count, edge audit, **no reader**. P2 scored subset needing a reader and agent endpoint. P3 full 800 pairs.
- **Scoring cost if run:** 1,600 histories at L2 plus 1,600 at L1 = 3,200 reader/agent calls per memory method. Prompt size extrapolated from railplan's released BM25 files (about 13 KB per L2 prompt, 7 KB per L1) puts the full run near 8 to 10 million prompt tokens. That is an estimate from one domain, not a quote.
- **Comparability:** scores are paper-comparable only with the same reader/agent models, temperature 0, reasoning and context length. Any substitute is reported as `paper_comparable: false`. Judge policy and spend go through `scripts/benchmarks/paid_budget_proxy.py` after an owner decision.

## Blockers

- No reader/agent endpoint is available or approved: L1 and L2 stay `not_scored` (null), never a proxy.
- The write-time edge audit has nothing to credit if the server never writes invalidation edges; that outcome is itself a finding for the server issue, not an adapter bug.
- Server questions (below) are filed, not coded.

## Scoring matrix

Scale 1 to 5, higher is better for every column. Judgement, not measurement; evidence is in the notes. **Effort is inverted: 5 = cheapest to run a first slice.** Recency by days since v1 at 2026-12-22: 30 or fewer = 5, 31 to 90 = 4, 91 to 180 = 3, 181 to 365 = 2, older = 1. The total is an unweighted sum out of 30 and is not a decision rule.

| Lead | source_quality | recency | automem_fit | reproducibility | leverage | effort | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **DC-Bench** (arXiv:2612.01503) | 4 | 5 (21 d) | 4 | 4 | 4 | 3 | **24** |
| DejaVuBench (arXiv:2612.10884) | 4 | 5 (15 d) | 3 | 1 | 3 | 1 | **17** |
| Beyond Recall (arXiv:2612.18117) | 4 | 5 (11 d) | 1 | 2 | 1 | 1 | **14** |

Notes:

- **DC-Bench.** source_quality 4: preprint without a venue, but every paper table is regenerated from released outputs, and the README discloses its own baseline bug. recency 5. automem_fit 4: the no-write-model retrieval row maps one to one onto Add/Search; docked for synthetic UI trajectories, and because the `t_invalid` / `INVALIDATED_BY` axis is not scored by the benchmark. reproducibility 4: MIT plus CC BY, pinned revisions, offline scoring; docked because the full run needs two vLLM-served Qwen models. leverage 4: L1 versus L2 separates "retrieved" from "used", with Mem0, MemGPT and full history as released reference rows. effort 3: a small adapter, but 81k writes, strict arm isolation and a model-serving dependency.
- **DejaVuBench.** source_quality 4: NVIDIA/EPFL, nine models, a 102-respondent motivating survey (single organisation, which the paper flags). reproducibility 1: the arXiv comment says "we will release the code base and tasks soon"; no official repository or dataset was found on GitHub or HF on 2026-12-22. effort 1: six suites, nine models, 6 to 35M new tokens per run. automem_fit 3: PolicyDesk's mid-stream policy changes test exactly the stale-memory and supersession behaviour `t_invalid` / `INVALIDATED_BY` are for, but AutoMem would be one of the external-memory arms under an agent-managed harness, not a recall endpoint run.
- **Beyond Recall.** source_quality 4: AAAI-27 main track, human-reviewed examples. reproducibility 2: repo and dataset exist, but the top-level `LICENSE` reads "LICENSING DECISION PENDING", the HF card declares no licence, and media is distributed separately. automem_fit 1: evidence is images, PDFs and video.

## Secondary leads

### DejaVuBench — watchlist, not buildable yet

[arXiv:2612.10884](https://arxiv.org/abs/2612.10884) (cs.LG, v1 2026-12-07, paper CC BY 4.0), Fan, Gronskiy, Vasseur, Nushi (NVIDIA, EPFL). Six ultra-long-horizon suites in two settings: **cross-task** DABStep (447 tasks), PolicyDesk (1,000: 900 tickets plus 100 interruptions, with policy changes at predefined points) and APIArch (500: 400 core plus 100 noise); **cross-attempt** SBV-Hard (45), EdgeBench-Lite (10) and SWE-Marathon. Memory arms: in-context carryover, an agent-managed file store, and Mem0. Paper-reported: pass-rate standard deviation across seeds up to 41 points with memory versus at most 5 without, external memory cuts exploration cost but does not consistently raise success, and a **memory audit of more than 10k read and write events** classifies each as helpful, neutral or harmful with an LLM judge. (PDF sha256 `bfca4c3e87cab563…`.)

- **Availability:** none. No official repository or dataset found (GitHub and HF searches for `DejaVuBench`, `PolicyDesk`, `APIArch`, `deskops`, `LedgerCo`). `atr-one/dejavubench-replication` (MIT, 2026-12-15) and an HF copy are an **unaffiliated** 200-record mini-replication with a different design; they are not the benchmark and are not pinned or used.
- **Revisit when:** an official repository or dataset with a licence, task loader, verifier and the audit prompts appears. Then re-score reproducibility and effort.
- **AutoMem angle if it does:** the stale-memory arm (policy change, then check whether the old rule is still applied) is where supersession edges would matter; the read/write audit protocol is a candidate for existing hook-replay traces. Unscoped.

### Beyond Recall — out of scope

[arXiv:2612.18117](https://arxiv.org/abs/2612.18117) (cs.AI, v1 2026-12-11, AAAI-27 main track), Wang, Chen, Xue, Guo, Wu. 1,865 images, 85 multi-page PDFs and 314 videos; 11 tasks in retrieval, reasoning and management; 1,163 trajectories, 1,269 QA pairs, 23,775 timestamped sessions. Paper-reported: complete evidence access averages 70.0% but answer accuracy on those cases is 40.7%. Code [`Moritze-Chenyu/BeyondRecall@22ec8fc3e003913b5693eff16199aecec45788bd`](https://github.com/Moritze-Chenyu/BeyondRecall/tree/22ec8fc3e003913b5693eff16199aecec45788bd) (2026-10-12) and HF `Moritze-Chenyu/BeyondRecall@b9ec71b0a22dc36f08c28b51e4cdaf9979213a68`; **no licence grant** (notice file only, proposal Apache-2.0 plus CC BY 4.0 not adopted). It bundles Mem0, A-MEM and MIRIX snapshots under their own licences. The questions are built to need multimodal evidence, so no text-only subset is assumed. Not tracked beyond this note; same multimodal-provenance gap as #54.

## Acceptance checklist (tracking issue body)

- [x] Dedupe, pin, licence and availability desk review (this doc).
- [ ] P0 preflight `runners/dcbench/` (stdlib only): verify the pinned code commit, HF revision and the sha256 above; no model call; exits non-zero when blocked and records null scores.
- [ ] Adapter with loopback-IP-only transport, no redirects, no proxy, exact-tag arm isolation, manifest-only cleanup, foreign-id leak assertion, query invariant assertion (no probe text in the query), fake-transport unit tests.
- [ ] P1 wiring smoke on a dedicated loopback stack with local embeddings (16 arms, about 800 writes): report `evidence_hit@5` with `not_applicable` explicit, leak count, edge audit (`t_valid` set, `t_invalid` set, `PRECEDED_BY`, `SIMILAR_TO`, `INVALIDATED_BY`, `EVOLVED_INTO` counts), server provider config, AutoMem commit. Report the timestamp scheme used.
- [ ] L1 and L2 reported separately, per domain, change type and recall-distance band, with denominators; `not_scored` with null values whenever the reader or agent endpoint is missing. Paper rows stay labelled paper-reported. `paper_comparable` stated.
- [ ] Owner decision recorded on the reader/agent endpoints and spend cap before any P2 run.
- [ ] Capture `python3 -m unittest discover -s runners -p 'test_*.py'` in the PR.
- [ ] Out of scope: changes to `automem`, a DC-Ledger-style writer, supersession written from gold, DejaVuBench and Beyond Recall (above).
