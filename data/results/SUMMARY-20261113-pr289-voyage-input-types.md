# PR #289 Voyage `input_type` roles eval

Date: 2026-11-13

PR: [verygoodplugins/automem#289](https://github.com/verygoodplugins/automem/pull/289) (`feat/voyage-input-types`, head `baf98ee`)
Merge base: `1a7ba1a` (develop tip `0f6af30` was not used; it carries #283 search changes)

This is a PR-specific A/B on the automem-evals harness, not an official benchmark result.

> Superseded the same day by `SUMMARY-20261113-gated-flag-sweep.md`. Its keyword-bag rewrite of the BEAM
> questions gave `query` a source MRR@10 gain of +0.020 (CI +0.009, +0.032). That reverses the keyword-query
> worry this writeup raised from `SS-PS-PCI-V2`.

## What was tested

The PR adds `VOYAGE_INPUT_TYPES=off|query|both` (default `off`). The arm that matters is
`off` vs `query`: `query` sends `input_type=query` on the recall-query embedding only,
against existing untyped stored vectors. `both` was not tested (needs a document-side re-embed).

Design: one PR image per corpus, seeded once with untyped vectors, then the API container
is recreated with only `VOYAGE_INPUT_TYPES` flipped. Same memory IDs, same stored vectors,
same enrichment state in both arms. Each arm was checked in the API logs (`Voyage input_type:
query on recall only` present in `query`, absent in `off`).

| stack | code | data | port |
|---|---|---|---|
| `pr289-v1` | PR head | `corpus_v1` snapshot (78) + 8 associations | 8291 |
| `pr289-v2` | PR head | `corpus_v2` snapshot (370) | 8292 |
| `pr289-beam` | PR head | BEAM 100K, 20 conversations, 29,902 memories | 8293 |
| `pr289-base` | merge base | `corpus_v2` snapshot (370) | 8295 |

The BEAM stack was frozen before scoring: after ingest, the API was recreated with
`JIT_ENRICHMENT_ENABLED=false`, which also drops the in-memory enrichment queue. Only about 405 of
29,902 memories (~1.4%) were ever enriched. **Absolute BEAM numbers here are not comparable to the
2026-06-13 run (75.5% pass); only the `off` → `query` deltas are meaningful.** The corpus stacks
were left at defaults and fully drained before scoring.

Suites: `session_start_v1` and `session_start_v2` across all 13 rulesets, `graph_expansion_v1`,
`client_side_expand`, the current-state probes, and the BEAM 100K retrieval proxy (400 questions).

## Harness fix needed first: the seed corpora have aged out

On the first pass every phase-2 scenario returned **0 results** under every ruleset. The
corpus generators use a fixed `NOW` (v1 2026-04-17, v2 2026-04-18), and phase-2 rulesets apply
`time_query` of 30 or 90 days. By November the whole corpus is outside every window, so the
session-start suites silently stopped measuring semantic recall.

For this run, every `timestamp` / `t_valid` was shifted forward by whole days so the generator
`NOW` lands on 2026-11-13 (209 days for v2, 210 for v1). Relative ages are preserved and
vectors are byte-identical. Phase 2 then returned the expected spread (`bare_tag_1m_v2`
41/44 hits on v1).

## Results

### Default (`off`) vs merge base: no change

`session_start_v2`, 195 cells: identical hits, MRR, nDCG@10 and P@5 in every cell.

### Noise floor (`off` → `off` repeat on the same stack)

| suite | phase-2 lists reordered | phase-2 result sets changed | metric changes |
|---|---:|---:|---:|
| `session_start_v1` | 1/78 | 0 | 0 |
| `session_start_v2` | 7/143 | 1 | 0 |
| `graph_expansion_v1` | 3/39 | 0 | 0 |
| BEAM 100K (top-10 lists) | 6/400 | n/a | 0 |

### `off` → `query`

The flag clearly changes rankings: 71/78 (v1) and 126/143 (v2) phase-2 lists reordered,
against a floor of 1 and 7. Phase 1 (tag-only, no query embedding) is unchanged, as expected.

| suite | phase | hits | MRR | nDCG@10 | P@5 |
|---|---|---|---|---|---|
| `session_start_v1` | 2 (78 cells) | 178 → 177 | 0.846 → 0.846 | 0.732 → 0.716 | 0.385 → 0.385 |
| `session_start_v1` | 3 (39 cells) | 52 → 52 | 1.000 → 1.000 | 1.000 → 1.000 | 0.267 → 0.267 |
| `session_start_v2` | 2 (143 cells) | 217 → 213 | 0.513 → 0.498 | 0.413 → 0.402 | 0.263 → 0.227 |
| `session_start_v2` | 3 (39 cells) | 78 → 78 | 1.000 → 1.000 | 0.853 → 0.853 | 0.400 → 0.400 |
| `graph_expansion_v1` | 2 (39 cells) | 55 → 57 | 0.523 → 0.524 | 0.461 → 0.457 | 0.164 → 0.164 |

Recommended ruleset `bare_tag_1m_v2` alone (phases 2+3):

| suite | hits | MRR | nDCG@10 | P@5 |
|---|---|---|---|---|
| `session_start_v1` | 21 → 21 / 24 | 1.000 → 1.000 | 0.904 → 0.894 | 0.400 → 0.400 |
| `session_start_v2` | 28 → 28 / 41 | 0.857 → 0.810 | 0.687 → 0.674 | 0.357 → 0.357 |
| `graph_expansion_v1` | 5 → 5 / 7 | 0.683 → 0.684 | 0.552 → 0.552 | 0.267 → 0.267 |

Per scenario (mean ΔnDCG across rulesets), 26 phase-2/3 scenarios: 2 better, 6 worse, 18 unchanged.
Five of the six "worse" are under 0.06 nDCG.
The v2 aggregate drop is mostly one scenario: `SS-PS-PCI-V2` ("PCI compliance tokenization payment
card handling"), where the three PCI memories slide from ranks 2/4/5 to 6/8/11 behind other
payment-service memories in 11 of 13 rulesets (ΔP@5 −0.46). `SS-VID-DRM-V2` moved the other way
(ΔnDCG +0.17). `bare_tag_1m_v2` is unaffected on PCI. Its v2 MRR drop (0.857 → 0.810) comes from
`SS-VID-SLUG-COLLISION`, where the first expected hit moved from rank 1 to rank 3 (nDCG 0.85 → 0.675).
A v2 `query` → `query` repeat reproduced every one of these cells exactly (0 metric changes).

Current-state probes: 6/6 in both arms. Client-side expansion: identical hit lines.

### BEAM 100K retrieval proxy (400 questions)

The runner stores the top 10 IDs per question, so the rank metrics are @10. Source-chat MRR
uses the manifest's chunk → source-chat mapping.

| metric | `off` | `query` | Δ |
|---|---:|---:|---:|
| pass rate | 74.25% | 74.50% | +0.25 pt |
| mean proxy score | 0.5930 | 0.5949 | +0.0019 (95% CI −0.0030, +0.0072) |
| source-chat hit rate (top 50) | 83.66% | 83.94% | +0.28 pt |
| source-chat MRR@10 (n=355) | 0.4614 | 0.4658 | +0.0044 (95% CI −0.0032, +0.0127) |
| source hit@1 | 36.34% | 36.62% | +0.28 pt |
| source hit@5 | 58.87% | 60.56% | +1.69 pt |
| source hit@10 | 66.20% | 66.76% | +0.56 pt |

367/400 top-10 lists changed (floor: 6/400, with zero metric movement), so every BEAM delta
below is the flag, not drift. Per question: source-MRR 28 better, 16 worse, 311 tied; 2 passes
gained, 1 lost. Largest
per-ability moves: event_ordering +0.016 proxy, information_extraction +0.014 source-MRR,
temporal_reasoning −0.015 source-MRR.

## Takeaway

- At the default (`off`) the PR is a no-op on this harness, confirmed against the merge base.
- `query` mode changes rankings deterministically: run-to-run drift is near zero, and repeats
  reproduce the changes exactly. The size and direction of the resulting score change are within
  sampling uncertainty for the number of queries we have. BEAM, the closest thing here to
  natural-language agent queries over conversational memory, leans slightly positive across
  400 questions (hit@5 +1.7 pt, source-MRR@10 +0.004), with every CI spanning 0.
  On the synthetic session-start corpora, whose queries are keyword strings, 2 of 26 scenarios
  got better and 6 got worse. A sign test on that split is nowhere near significant, and most of
  the aggregate drop comes from one scenario (`SS-PS-PCI-V2`).
- Nothing here contradicts the PR's production evidence (+0.045 nDCG@10 on 200 real queries),
  but nothing here reproduces it either. Keeping the default `off` is consistent with this run.
  A LoCoMo pass in the automem repo remains the gate the PR itself names for a default change.

## Artifacts

- Per-arm JSON (ranked IDs, MRR, nDCG) and markdown reports: `data/results/pr289/`
- BEAM runs: `data/results/beam-retrieval/pr289-beam100k-{off,query,off-repeat}/` (gitignored)
- Manifests: `data/seed_memories/corpus_v{1,2}-pr289-*.manifest.json` (gitignored)
