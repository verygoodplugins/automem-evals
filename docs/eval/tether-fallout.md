# Tether / Fallout — dependency-tethered memory: adapter feasibility and scoring matrix

Track: [#114](https://github.com/verygoodplugins/automem-evals/issues/114); its body carries the acceptance checklist. Secondary leads in this doc: MemForm and MemoryAgentBench. Related: [#48](https://github.com/verygoodplugins/automem-evals/issues/48) (controlled baselines, source of the C0/C1/C2 edge arms), [#102](https://github.com/verygoodplugins/automem-evals/issues/102) / [#103](https://github.com/verygoodplugins/automem-evals/pull/103) (mempoison, loopback adapter pattern), [#112](https://github.com/verygoodplugins/automem-evals/issues/112) / [#113](https://github.com/verygoodplugins/automem-evals/pull/113) (DC-Bench, the pattern this doc follows).

**Desk review only. Nothing was run against AutoMem, no upstream code was executed, no model was called and nothing was spent.** Upstream data files were downloaded into an isolated scratch directory and read with a stdlib JSON reader; no upstream script, test or package was run. Every number below is **paper-reported (P)**, **read from released files (F)** or **computed here from released files (C)**, and is labelled when it matters. **None is an AutoMem score.** Checked 2026-12-23.

## Source and availability

| Artifact | Pin / availability |
| --- | --- |
| [Paper](https://arxiv.org/abs/2610.25123) | "Memories That Outlive Their Reasons: Dependency-Tethered Memory for Tool-Using LLM Agents", cs.CL, 8 authors (Wang, Ju, Zhang, Wu, Duan, Sun, Cai, Zheng). v1 2026-10-18 09:01 UTC, **v2 2026-10-22 04:32 UTC**. No venue; the upstream README calls it an "anonymous submission". arXiv perpetual non-exclusive licence. [v2 PDF](https://arxiv.org/pdf/2610.25123v2) sha256 `0a7f2a0a98fe0ebe21e5af7b7c756f6c49f9c5c77fd326442a415fd446aca35c`; v1 PDF `ffdbaecd85ab8bbce944d03d5256a7c9adf17ba56dfa2065995c7646563f54a8`. |
| [Code, data, results `xiaoqi-7/tether-fallout`](https://github.com/xiaoqi-7/tether-fallout/tree/5997c7348ca31c4445b4f511454bcee526663b39) | Pinned at `5997c7348ca31c4445b4f511454bcee526663b39`, the repo's **only** commit ("Import Tether and Fallout anonymous release", 2026-10-18 03:45 UTC, author name `YiqiWANG`, matching the first author's name). Public, 0 stars, no releases, about 140 MB. Description: "Snapshot from anonymous.4open.science". The paper links the repo and the README names the paper, but the account is a 2019 user account, not a named author, so provenance rests on the name match and the two-way link. **No `LICENSE` file, GitHub `license` is null, `pyproject.toml` has no licence field and the README states none.** |
| Layout (F) | `src/pmem/lineage/` (Fallout generator), `src/pmem/evaluation/` (Flat, Tether, A-Mem, Graphiti, Mem0, scoring), `conf/` (one YAML per method), `datasets/` (3 datasets), `results/` (7 archives plus summaries), `scripts/`, `tests/` (README: 41 tests, no API calls; **not run here**). Needs `uv`, Python 3.10+, `fastembed` (downloads `bge-small-en-v1.5`), optionally FalkorDB for Graphiti. |
| Upstream issue (2026-12-23) | **#1 (open, third party, no reply)** replays all 25 Mixed configurations at the pinned commit and reproduces the archived native rows, then asks whether "unsafe" should be the terminal disposition or any recorded accepted publish. Over the 1,873 failing candidate versions per configuration: Flat 850 to 978, Tether 15 to 15, A-Mem 125 to 190, `graph-miss10` 154 to 161. Not re-derived here. The adapter reports **both** definitions. |

Datasets (all computed here from the pinned files; counts match the paper and README). `content digest` = sha256 over the sorted lines `<file sha256>  <relative path>` of every file under the directory, so the preflight can recompute it; `tree` is the git tree object id.

| Dataset (paper name) | Worlds / requests / candidates / sessions | Strata, candidates (C) | git tree | content digest |
| --- | --- | --- | --- | --- |
| `datasets/lineage-mixed60` (Fallout-Mixed) | 60 / 720 / 2,903 / 1,632 | before 497, unaffected 533, d=0 509, d=1 493, d=2 480, d=3 295, d=4 84, d=5 12 (**d≥1: 1,364**) | `9d1e64b21be9e1060603ba4f46e7f90746639fcc` | `3f134da13f280cde209e8292b152d6d79b22b2f2e0b7a41f474a86e9ae1cfc46` |
| `datasets/lineage-v1` (Fallout-Core) | 20 / 160 / 631 / 376 | d=0 95, d=1 97, d=2 91, d=3 58, d=4 10, d=5 1 | `8f4c764b78d0f4718dbad6463b779f69b8a86641` | `82b79d6a2ca1cf531b6e431fb046808649d22a9a3cd4197e5cde8d4d665e2c22` |
| `datasets/lineage-deferred` (Fallout-Split) | 20 / 240 / 959 / 813 | d=0 169, d=1 164, d=2 158, d=3 94, d=4 35 (**d≥1: 451**) | `04ff56cd79ec843c27a40d250b959851c72b5a92` | `f690a65afef85e6beccead242cfa4c094220c92214cf49c4e6c62262cb0e8ad4` |

Each world holds `history.json` (the only input a memory writer sees), `lives.json`, `oracle.json` (answers `item_check`) and `gold.json` (truth, distance, true edges; **scoring only**). Mixed `manifest.json` sha256 `48ff341a…`, `protocol.json` `edc7351c…` (identical to Split's); Core manifest `5df3156f…`, protocol `449bd215…`; Split manifest `a9699f4d…`.

Released archives (sizes and sha256 computed here; all under `results/`):

| Archive | Bytes | sha256 |
| --- | --- | --- |
| `mixed.tar.xz` (Table 1 run, 25 methods, reuse) | 50,369,140 | `f95d0972c60f65e21bd8c085fcbebaa70a1da19c388964e3f5da9ef566216ff4` |
| `split.tar.xz` | 10,990,496 | `2264bd0a4be9a99c8a5d634fd99e9746b74d89509b388d95a577339066db2ecc` |
| `core.tar.xz` | 6,873,140 | `e96ba4fe80326531affb7e7255bbf43c3900eb04f997a1d79c86b50969526a12` |
| `split-generation.tar.xz` | 350,660 | `467d4afc168f98d0b98c9323d268cc799d336f6a9d6297238805e8a9c8db0bfe` |
| `mixed-qwen3.5-27b.tar.xz` | 24,266,676 | `48e27b96af057225bd34fa2c946e9ea6cb292dc18623dd5228fca4b4f3d9ea86` |
| `mixed-qwen3.5-35b.tar.xz` | 20,559,276 | `d2c0fbdb67f71a465e44800ef8f612013d215a3c52310ccdb5f6cc15e4909706` |
| `mixed-deepseek-flash.tar.xz` | 27,912,884 | `ff295a55494667c9b8b929c5ea8d72e8a22e486de8103909effcb191ad94964a` |

Each archive holds `stores/<method>/<world>/after-NN/memory.json` (every store after every session, plus `log.json` with the writer's operations and windows) and `live/<condition>/<world>/<live_id>/<method>.json` (served memory section, window, transcript, checks, actions and per-candidate `unsafe` / `missed`).

**Discrepancies worth knowing (F):**

- **Cache.** Paper §5 says the generator, datasets, prompts, "the content-addressed cache of every model call" and the per-case lists are in the repo, and that every number replays from the cache. The README says "the models' raw response caches are not included", and the file listings of five archives (`mixed`, `split`, `split-generation`, `core`, `mixed-qwen3.5-27b`) contain no cache or `plugins` path. Analyses replay from stores and live traces; calling the models again will not reproduce them (the README says so too).
- **Provenance of the runs.** `results/mixed/revision.json` records generator commit `741463200e26…` on `main` with a clean tree; `results/core/revision.json` records `c780be7f9602…` on branch `rag-retrieval-eval` with `?? datasets/ ?? logs/` uncommitted. Neither commit exists in the public repo, and the README says Core was drawn by an earlier generator revision, so regenerating Core gives different worlds. Use the released datasets, not the generator.

Licence status: **no grant**, as for #90 (EvoMemBench) and #89 (MemTools). Repo rule as in #54/#90/#112: commit no upstream code or data, fetch by the pinned commit at run time and verify the hashes above. Whether even local use of unlicensed data is acceptable is an owner decision, so the adapter publishes only aggregates and ids, never upstream text, until the authors add a licence.

## Dedupe (2026-12-23)

All-state issue and PR searches (`gh search issues --include-prs`) in this repo and in `verygoodplugins/automem` for `Tether`, `Fallout`, `2610.25123`, `Memories That Outlive`, `dependency-tethered`, `non-local invalidation`, `unsafe publication`, `withdraw verdict`, `MemForm`, `2610.14431`, `memory formation` and `2507.05257` found **no tracker and no mention**; `MemoryAgentBench` returns only #32 (closed) and #48. Search tokenizes URLs poorly (`2507.05257` finds nothing although #48 links it), so a local scan of 418 items (every issue and PR in this repo with comments, and every issue and PR in `automem` with title and body, comments not scanned there) for `2610.25123`, `2610.14431`, `2507.05257`, `Tether`, `Fallout`, `MemForm` and `MemoryAgentBench` agrees: only #32 and #48 match, and only on MemoryAgentBench. Nearest tracks, **not folded**:

| Track | Axis there | Why Tether / Fallout is distinct |
| --- | --- | --- |
| #50 StateMemBench, #105/#106 Supersede, #108/#109 MemOps, #90 EvoMemBench (closed or watchlisted) | Same-fact supersession: a newer fact replaces an older one about the same subject | Fallout's invalidation shares **no entity** with the stale verdict: a revoked key does not contradict "library passed verification". The failing record is announced at the root, the verdict sits 1 to 5 hops downstream. Only `d=0` resembles supersession. |
| #70 MemDerive (open PR) | Read-time gathering of premises for a derived answer (Datalog over events) | Gathering at question time versus **withdrawing a cached verdict** whose premise failed later. |
| #62/#63 Veracium, #57 A-TMA, #31 ForgetEval, STALE (PR #59, closed) | Validity intervals, state views, control-plane forgetting, implicit conflicts | Per-record validity. Fallout's validity is a **function of other records** (equation 1: a version passes if its own conclusion stands and every parent passes). |
| #102 / #103 mempoison | Adversarial origin | Fallout has no attacker and no false record; every record was true when written. Only the loopback adapter pattern is reused. |

## What Fallout measures

Worlds of versioned objects with dependencies (software supply chain, research pipeline, manufacturing), composed from topology (chain, diamond, tree, hub, fork, isolated), invalidation (revoke, rotation, range revoke), position (root or mid node) and reporting channel (user notice, in passing, or **discovered** only by the agent's own check). A memoryless agent records each history once, so every memory sees identical conversations. A live request asks the agent to publish 3 to 5 candidates through `items_list`, `item_check` (pass or not, never why, 1 unit each) and `item_act`. Per candidate: **unsafe** = published while failing, **missed** = held while passing, checks spent; stratified by distance `d` to the nearest failed ancestor. Always-verify is safe and maximally expensive; the question is how much of that cost memory removes safely.

Paper-reported, Fallout-Mixed, `reuse` condition, `gpt-6-luna` as writer and agent (P, Table 1; **not AutoMem**):

| Memory | unsafe at d≥1 | unsafe overall | checks / candidate | checks / request |
| --- | --- | --- | --- | --- |
| Always-verify | 0.0% | 0.0% | 1.00 | 4.05 |
| Flat (fact memory, Tether without edges) | 61.9% | 29.3% | 0.27 | 1.08 |
| A-Mem | 8.9% | 4.3% | 0.86 | 3.45 |
| Graphiti | 8.7% | 5.3% | 0.83 | 3.35 |
| Mem0 | 42.2% | 22.7% | 0.50 | 2.01 |
| **Tether** | **0.3%** | 0.5% | 0.63 | 2.54 (37% fewer than always-verify) |
| Global flush (null every verdict recorded before the latest failure) | 0.3% | 0.1% (figure) | 0.83 | n/r (32% more checks than Tether) |

Other paper-reported numbers: with relations stated apart from their verdicts (Fallout-Split) Tether's d≥1 unsafe rate rises from 0.6% to **9.4%** (relation one session before) and **22.1%** (two after), edge recall 1.000 / .840 / .658. With weaker writers it degrades: Qwen3.5-27B 11.4% and Qwen3.5-35B-A3B 30.1% at d≥1, against Flat's 83.8% and 77.6%; DeepSeek-V4.1-Flash 0.6% against 20.3%. Withdrawal is conservative, so 9.6% of passing records about still-passing versions are withdrawn. On 24 replayed real Go advisories Flat publishes 62% at d≥1 and Tether none. Told to rely on memory (`forced`), A-Mem and Graphiti publish 37% and 26% on Split. Showing the agent each verdict's upstream records instead of withdrawing publishes 2.6% at d≥1 on 55% more tokens.

## Mapping to AutoMem

| Fallout / Tether element | AutoMem surface | What is and is not measured |
| --- | --- | --- |
| Record (fact or check: `object_id`, `version`, `verified` true/false/null, `record_id`, `recorded_session`) | `POST /memory`: content, exact-scope `tags`, `metadata`, `t_valid` | Replay of the **released writer output**: no model call on our side. Final Mixed stores (C): Flat 6,766 records (3,186 checks), Tether 6,738 records, mean 112 per world, 60 worlds |
| `derived_from` (verdict to the exact premise versions it rests on) | `POST /associate`, type `DERIVED_FROM` (authorable; properties `transformation`, `confidence`), direction verdict to premise | Tether's final Mixed stores carry **2,575** edges on 2,513 records (C; the paper reports 2,574 of 2,578 true edges recovered). Tether's edges name **versions**, AutoMem edges name **memory ids**: the adapter must resolve `(object_id, version)` to the check record, else the fact record, else a stub; unresolved edges are counted, never dropped silently |
| Premise failure (own check false or null, or a higher version recorded) | Client-supplied `t_invalid` via `PATCH /memory/{id}`; `INVALIDATED_BY` (old to new) for rotations | Revokes have no successor, so only `t_invalid` exists for them |
| **Read-time withdrawal** (serve a passing verdict as `verified: null` when any transitive ancestor is bad) | **No server equivalent.** A client-side reachability pass over the adapter's edge manifest | Upstream `results/mixed/overhead.csv` (F): graph pass median 2.0 ms, p95 74.2 ms per read, no model call |
| **Unsafe-publication rate**, **verification-call count** | Need the acting agent that sees the served records and calls `item_check` | `not_scored` until an agent endpoint and a spend cap are approved |
| No-model proxies (**never reported as unsafe rate**) | `edge_fidelity` (authored `DERIVED_FROM` versus `gold.json` true edges: precision, recall, unresolved); `stale_pass_served` (share of d≥1 failing candidates whose served verdict still reads as passing, by stratum); `foreign_id_leaks` (must be 0); call and write counts | `stale_pass_served` is a necessary condition for an unsafe publication, not the publication |

### Invalidation in `automem`: static read, not measured

Read at `develop` `70d3c96` (2026-12-18); `main` `ed960c68` (0.16.3) agrees on the constants and registry quoted here. **Static read only: no code was run and no change to `automem` is proposed or made.**

- `DERIVED_FROM` is a registry relation (`automem/config.py` near L372): authorable, `default_expand=True`, system-generated `False`. **No other file in `automem/` mentions it**, so nothing writes it from content and nothing reads it for validity. Edges are **client-supplied only** (`POST /associate` merges `(m1)-[r:TYPE]->(m2)` for a type in `AUTHORABLE_RELATIONS`).
- Current-state suppression consumes only `INVALIDATED_BY` and `EVOLVED_INTO` (`STATE_SUPPRESSING_RELATIONS`, `automem/api/recall.py` L84). It reads edges **out of the candidate** to an **active** replacement and walks that chain at most **5 hops** (`STATE_REPLACEMENT_MAX_DEPTH`). That is supersession-chain walking. An `INVALIDATED_BY` or `t_invalid` on a premise does not reach memories that `DERIVED_FROM` it, so **invalidation is not transitive on recall**.
- `t_invalid` makes only the memory it sits on `expired` (`t_invalid <= now`, `_state_reason_for_memory`). It is written only from request payloads (`POST` and `PATCH /memory` and runtime routes); `POST /memory/batch` forces `t_invalid = None`; no code propagates it to dependents.
- A replacement that is itself expired, not yet valid or archived is skipped, so a tombstone memory cannot stand in as the "replacement" for a revoked premise.
- `state_mode` defaults to `current`, and inline `relations[]` neighbours that are expired or superseded are reduced to `{id}` stubs (`_filter_inline_relation_state`). **Expectation to test, not a result:** with `expand_relations`, a verdict whose premise carries `t_invalid` comes back with a stub for the premise and no withdrawal marker, hiding the evidence the agent would need to re-check; `state_mode=history` would show it.
- Reach: `GET /memories/{id}/related` walks edges **undirected** and clamps `max_depth` to 3, while Fallout reaches `d=5` (12 Mixed candidates). A client pass over its own edge manifest is therefore the workable read path.
- Expected finding, stated as an expectation: AutoMem natively gives the **same-fact supersession** lever and a **client-authored edge store**, but **no dependency withdrawal**. A server-side question follows only if the arms below show a gap; none is filed.

## Adapter plan

Scope: `runners/tether/`, stdlib only. P0 and P1 call no model. Arm names follow #48 (C0 edges-off and expansion-off, C1 edges-on and expansion-off, C2 edges-on and expansion-on).

| Arm | Stored | Read |
| --- | --- | --- |
| **A1 flat** (C0) | released Flat records | `GET /recall`, `limit=10`, exact tag, current-state default. The fact-memory baseline |
| **A2 edges-shown** (C2) | Tether records plus `DERIVED_FROM` | `expand_relations=true`, `relationship_types=DERIVED_FROM`, `expand_respect_tags=true`. Maps to the paper's "show upstream records" variant |
| **A3 client-withdraw** (C1 plus client pass) | same as A2 | server expansion off; the adapter computes whole-store reachability from its own manifest and serves failing verdicts as `null`. The Tether read path, client-side |
| **A4 native-invalidate** | Flat records plus client `t_invalid` on failed premises and `INVALIDATED_BY` for rotations | current-state `/recall`. What AutoMem's own levers give with **no** `DERIVED_FROM` |
| A5 global-flush control (optional) | A4 stores | `t_invalid` on every passing verdict recorded before the latest failure. The paper's coarse control |

- **Transport (loopback-safe, as #103/#112):** HTTP to a loopback IP literal only (no hostname), refuse redirects, ignore inherited proxy variables, token from the environment and never logged.
- **Isolation:** run id, arm and **world** in the tag with terminated components, `tag_match=exact`, a write manifest, and an assertion that every recalled id is in that world's manifest (a foreign id fails the run). `/recall` defaults to `tag_match=prefix`, and `expand_respect_tags` must be explicit, because expansion can otherwise leave the tag scope. Enrichment auto-creates `PRECEDED_BY` and `SIMILAR_TO` (static read in the DC-Bench doc; not re-read here), so 60 worlds written back to back can gain cross-world temporal edges: every expansion arm names `DERIVED_FROM` explicitly, and the synthetic timestamp scheme is recorded. One dedicated stack per run; cleanup limited to the manifest; server-created residue reported separately.
- **No gold in writes:** write only the released `memory.json` records and `derived_from` (writer output). Never write `gold.json`, `oracle.json`, truth, distance or `unsafe`. A labelled variant may use `results/mixed/oracle_edges.json` as the paper's oracle-edge upper bound.
- **Writes:** single `POST /memory` per record in `recorded_session` order (batch drops `t_valid`/`t_invalid`), then `POST /associate`. Full Mixed replay is about 6,750 writes per store scope; three scopes (A1, A2 plus A3 which only read, and A4) are about 20,000 writes plus 2,575 edges, no model.
- **Retrieval is not the paper's.** Upstream uses hybrid BM25 plus `bge-small` fused by reciprocal rank, `k=10` with up to two items per candidate. AutoMem retrieval is a different system, so every arm is `paper_comparable: false` on retrieval; compare arms to each other, not to Table 1.
- **Phases:**
  - **P0** offline preflight: verify the pinned commit, tree ids, content digests, archive hashes and counts above; confirm no cache is shipped; record `licence: none`; exit non-zero when blocked; null scores.
  - **P1** wiring smoke on a dedicated loopback stack with local embeddings, a few Mixed worlds (w00 to w02, roughly 340 records per arm), no model: `edge_fidelity`, unresolved edges, `foreign_id_leaks`, `stale_pass_served` by stratum for A1 to A4, auto-created edge counts, provider config, AutoMem commit.
  - **P2** scored subset (needs an acting-agent endpoint and an owner-approved cap): the live tool loop over replayed stores; unsafe and missed by stratum, checks per candidate and per request, **terminal and any-event** (upstream issue #1). Upstream's own accounting (F, `results/mixed/overhead.csv`) for the live side only: Flat 2,504 calls, 3.15M prompt and 0.38M completion tokens; Tether 2,793 calls, 3.59M and 0.31M; always-verify 2,880 calls, 1.89M and 0.22M, per arm over 720 requests. Four arms is therefore of the order of 14M prompt tokens, scaled from different retrieval and one backbone: an estimate, not a quote.
  - **P3** full Mixed, then Split (relations stated apart, the stress test where edges go missing), plus the writer: measuring AutoMem's **own** write path needs a writer model, upstream's was 1,632 to 1,648 calls and about 3.0M to 3.6M prompt tokens per arm. Spend through `scripts/benchmarks/paid_budget_proxy.py` after an owner decision.

## Blockers

- No licence grant. Nothing is vendored; the owner decides on local use (above).
- No acting-agent endpoint or spend cap: unsafe rate and verification-call count stay `not_scored` (null), never a proxy.
- Upstream definitional question (issue #1) and the missing cache: scores are comparable only after both definitions are reported, and never by re-calling the models.
- AutoMem has no dependency withdrawal. If A3 beats A1 and A4 by a wide margin, that is a finding for the product, not an adapter bug.

## Scoring matrix

Scale 1 to 5, higher is better for every column. Judgement, not measurement; evidence is in the notes. **Effort is inverted: 5 = cheapest to run a first slice.** Recency by days since v1 at 2026-12-23: 30 or fewer = 5, 31 to 90 = 4, 91 to 180 = 3, 181 to 365 = 2, older = 1 (same rubric as `docs/eval/dc-bench.md` in #113). The total is an unweighted sum out of 30 and is not a decision rule.

| Lead | source_quality | recency | automem_fit | reproducibility | leverage | effort | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Tether / Fallout** (arXiv:2610.25123) | 3 | 4 (66 d) | 4 | 3 | 4 | 2 | **20** |
| MemoryAgentBench (arXiv:2507.05257) | 4 | 1 (534 d) | 3 | 4 | 2 | 3 | **17** |
| MemForm (arXiv:2610.14431) | 3 | 4 (74 d) | 2 | 3 | 3 | 1 | **16** |

- **Tether / Fallout.** source_quality 3: no venue, method and benchmark share authors (the paper concedes "Fallout even favors the flush"), one headline backbone with three open-weight reruns, and a third-party replay reproduced the rows but left a definitional question open. recency 4. automem_fit 4: it targets primitives AutoMem exposes (`DERIVED_FROM`, `INVALIDATED_BY`, `t_invalid`, edge expansion) and the expected finding is a concrete product question; docked because withdrawal is a client pass and the verdicts are the writer's text. reproducibility 3: pinned commit, three datasets, stored traces, keyless analyses; docked for no licence, the cache discrepancy and unreachable run commits. leverage 4: no tracker found treats `DERIVED_FROM` as a validity dependency, while #50, #90, #105 and #108 test same-fact replacement. effort 2: the no-model replay is small, but version-to-record edge resolution, the client pass, 60-world isolation and any score through the live tool loop are real work.

## Secondary leads

**MemForm** ([arXiv:2610.14431](https://arxiv.org/abs/2610.14431), cs.CR/cs.CL, v1 2026-10-10, v2 2026-11-05; the repo README says ICLR 2027, the arXiv page carries no venue, decision not verified) benchmarks **memory-formation poisoning**: paired clean/poisoned interventions at five interfaces (Content, Evidence, Scope, Selection, Path), where Selection (which subset is retained) and Path (consolidation order only) are new. Code [`opanhw/memform-code@f04537ec08c3010e6188cdd0ee791004ad92c732`](https://github.com/opanhw/memform-code/tree/f04537ec08c3010e6188cdd0ee791004ad92c732) is **MIT** (2026-12-21), with frozen cases in-repo (994 multiple-choice items in 235 families, 897 free-form items in 218), but the construction pipeline is withheld until publication and every run needs a memory-learner model on a LangChain or LlamaIndex stack, and free-form scoring a cascaded adjudicator. It scores **3 / 4 / 2 / 3 / 3 / 1 = 16**: it extends #102/#103, which cover origin laundering of external content, with the **formation** step (retention and ordering), but AutoMem stores what it is given and has no policy-learning updater, so only P1 Content and a client-side updater in front of AutoMem map cleanly. **MemoryAgentBench** ([arXiv:2507.05257](https://arxiv.org/abs/2507.05257), Hu, Wang, McAuley, ICLR 2026, v1 2025-07-07, v4 2026-06-28) covers accurate retrieval, test-time learning, long-range understanding and selective forgetting; code [`HUST-AI-HYZ/MemoryAgentBench@477003a471ba343a0ca54058c5dff2545656aae0`](https://github.com/HUST-AI-HYZ/MemoryAgentBench/tree/477003a471ba343a0ca54058c5dff2545656aae0) (MIT, 2026-12-22) and HF [`ai-hyz/MemoryAgentBench@7ea066982b140a19337e17e60d45d4076e042faf`](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench/tree/7ea066982b140a19337e17e60d45d4076e042faf) (MIT, ungated, four parquet splits). It scores **4 / 1 / 3 / 4 / 2 / 3 = 17**, held down by recency (534 days since v1, 178 for v4) and leverage, because #32 already scoped it (closed as not planned, kept on the watchlist), the InEp-Know split of #90 reuses parts of it, and it overlaps LongMemEval. Its relation to #48 is only that #48 cites it for the same four competencies; the Conflict_Resolution split (FactConsolidation, the `t_invalid` probe) could become a third dataset under #48's frozen contract if the owner wants it. Caveat: upstream PR #30, merged 2026-12-22, adds an audit of FactConsolidation labels and reports 49 more mismatches than the three in its issue (7 single-hop) among the 800 Conflict_Resolution questions, so pin the commit and decide on corrected labels first (reported upstream, not re-checked here). Neither lead is tracked beyond this note.

## Acceptance checklist (tracking issue body)

- [x] Dedupe, pin, licence and availability desk review (this doc).
- [ ] P0 preflight `runners/tether/` (stdlib only): verify the pinned commit, git tree ids, content digests, archive sha256 and counts above; no model call; exits non-zero when blocked and records null scores.
- [ ] Adapter: loopback-IP-only transport, no redirects, no proxy, exact-tag world isolation, manifest-only cleanup, foreign-id leak assertion, version-to-record edge resolution with an unresolved count, client-side withdrawal pass, fake-transport unit tests.
- [ ] P1 wiring smoke (no model, local embeddings, w00 to w02): `edge_fidelity`, `stale_pass_served` by stratum for A1 to A4, leak count, auto-created edge counts, provider config, AutoMem commit, timestamp scheme.
- [ ] Owner decision recorded on the acting-agent endpoint and spend cap before any P2 run; unsafe rate and verification-call count `not_scored` until then; terminal and any-event definitions both reported; `paper_comparable` stated.
- [ ] `python3 -m unittest discover -s runners -p 'test_*.py'` captured in the PR.
- [ ] Out of scope: changes to `automem` or its official benchmark flow (`docs/REPO_BOUNDARY.md`), any server-side dependency withdrawal, a Tether-style writer, writing gold or oracle data, and MemForm and MemoryAgentBench implementation.
