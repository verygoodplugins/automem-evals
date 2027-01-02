# Should ordinary questions activate coding preferences?

**Use explicit hints for coding context and keep hybrid search.** The word “go” in “where should I go for the meeting?” previously promoted unrelated coding preferences. Across 80 MemOps follow-ups, taking both language names and style keywords out of free-text routing recovered evidence for five of six missed questions. Three more first results matched a cited turn. No correct first result was displaced.

This change leaves the ordinary query intact for semantic, lexical and graph search. Only explicit context can now give coding tags, Preference and Style memories that extra priority. It preserves caller-supplied `language` or `lang`, `active_path`, `context`, `context_tags`, `context_types` and `priority_ids`. A coding client can send `language=go`. A travel client can ask about Java without supplying any hint.

## What the audit found

I counted **two query triggers for the automatic coding profile and six other families of language-dependent rules** in the core path from memory classification to recall. Each family below groups related branches, regexes and word lists by the decision they control. Counts overlap across lists. The audit excludes HTTP options, file formats, security filters, benchmark-specific adapters and other repositories.

| Where | Evidence in the reviewed core | Impact |
|---|---|---|
| [Programming language](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/api/recall.py#L72-L99) | 20 aliases for nine languages, plus 13 file extensions | Previously interpreted ordinary words such as go, rust, java and swift as programming context. Preserve explicit hints and path extensions. |
| [Coding style](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/api/recall.py#L1145-L1206) | Nine style or preference terms, five default priority tags and two priority types | Either trigger can give a matching type 0.25 extra, prioritize tags or inject results. Remove both triggers from free text. Explicit context is still interpreted. |
| [Search terms](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/text.py#L10-L38) | 25 English stopwords. The tokenizer also drops single-character tokens and short ASCII terms. | Can remove useful evidence such as “before” or “after”. Keeping every stopword helped citation coverage but displaced correct first results. |
| [Metadata matching](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/search/runtime_recall_helpers.py#L30-L104) | 15 distinct label phrases for 12 fields, 19 query stopwords and 16 field tokens | Words such as “model” or “project” affect how metadata matches are interpreted. ASCII normalization loses non-Latin text. Keep the field allowlist and privacy exclusions independent from any language policy. |
| [Optional decomposition](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/api/recall.py#L2522-L2565) | 58 excluded entity tokens, 76 topic exclusions, capitalization and possessive rules. The topics career, job or work can add “interests goals plans”. | The generated search has no counterpart in most languages. Decomposition defaults off. Topic extraction uses ASCII words of at least four letters. |
| [Optional recency](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/time.py#L5-L27) | 14 English words or phrases can signal present-time intent | Only active in automatic recency mode, which is off by default. Explicit time filters have a separate English phrase parser. |
| [Classification](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/classification/memory_classifier.py#L13-L89) | 49 English regexes across seven memory types | The rules run before the requested model. They supplied 1,115 of 5,427 types here. An all-model comparison would require fresh labels for those turns. |
| [Entity extraction](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/entity_extraction.py#L68-L125) and [quality filters](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/entity_quality.py#L27-L325) | 11 entity stopwords, 20 blocked strings, ten code suffixes, English extraction patterns, a default English spaCy model and separate quality lists | Filters affect which people, projects and tools can become graph evidence. [Pattern descriptions](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/enrichment/runtime_helpers.py#L139-L153) also favor ASCII terms. Evaluate missed names alongside noise before relaxing these filters. |

These are the eight main behavior families identified in the reviewed Python paths. The two query triggers share one consequence. A token match in an opt-in parser or a filter is not equivalent to changing the rank of every memory with a given type.

## How common is the problem?

I ran the old and revised profile builders directly on the public question text. Before the fix the profile fired on 23 of the first 304 LoCoMo questions, 59 of all 1,986 LoCoMo questions and 11 of 500 LongMemEval-S questions. Of the 70 triggers across the two complete datasets, 63 were “go”, two were “python” and five were style words. Afterward no unhinted question activated the profile. All 20 aliases supplied explicitly and all 13 known file extensions retained their previous profiles.

This measures trigger incidence. It does not measure answer accuracy. The LoCoMo-mini set is a subset of LoCoMo. No snapshot stack, paid judge or hosted embedding provider ran.

## Retrieval comparison

The [earlier writer run](SUMMARY-20270101-memops-writers.md) supplied the frozen public histories, scores to check against, Luna predictions and association choices. There are four topics, each with five histories of 50 conversations and five probes per history. The first per history is excluded to preserve the same 80-question comparison. The same 259 citations and ten-result cap apply in each row.

“First” counts questions whose first result is cited. “Citations” counts individual cited turns found in five. “Any” and “All” count questions. Gains and losses compare the number of sources in five with the stock control. Lost first counts formerly correct first results displaced, even if other questions improved. Timing is the median of the four per-job medians in milliseconds, excluding embedding and transit. Fixed pass order makes timing descriptive only.

| Configuration | First | Citations in five | Any in five | Any in ten | All in ten | Gains / losses | Lost first | ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 36 | 104 | 68 | 74 | 26 | 0 / 0 | 0 | 57.8 |
| Remove language trigger only | 37 | 106 | 70 | 76 | 26 | 2 / 0 | 0 | 63.3 |
| Remove style trigger only | 37 | 107 | 68 | 77 | 26 | 4 / 3 | 0 | 53.5 |
| **Explicit context only** | 39 | 110 | 71 | 79 | 26 | 7 / 3 | 0 | 58.1 |
| Keep stopwords | 35 | 124 | 74 | 79 | 28 | 19 / 2 | 6 | 57.2 |
| Zero literal bonuses | 28 | 99 | 64 | 73 | 27 | 11 / 17 | 16 | 73.6 |
| Vector score | 33 | 109 | 70 | 78 | 31 | 20 / 19 | 15 | 63.4 |
| Expand links | 38 | 107 | 69 | 78 | 28 | 15 / 15 | 1 | 74.3 |
| Expand and zero literal bonuses | 10 | 65 | 51 | 72 | 21 | 12 / 42 | 27 | 71.8 |
| Vector and relation scores | 23 | 84 | 56 | 76 | 25 | 15 / 38 | 20 | 72.2 |
| Preserve connected memories | 41 | 131 | 76 | 79 | 33 | 25 / 3 | 0 | 66.4 |
| Preserve and expand | 38 | 111 | 73 | 80 | 24 | 15 / 11 | 1 | 84.6 |

- The language-only and style-only removals each leave the other trigger enabled. All remaining variants start from explicit context. The 67 follow-ups that never triggered a profile kept identical rankings under the fix. On the other 13, seven gained first-five evidence and three lost their only cited turn in five. Their first cited ranks moved from 3 to 6, 5 to 7 and 5 to 7. Net first-five gains by topic were +2, +5, 0 and −1.
- The stopword trial bypasses the common search stopword set. The literal-score trial sets keyword, metadata, exact and tag weights to zero. The vector-score trial also zeros importance, recency and confidence. Candidate generation is unchanged. This tests scoring, not a pure vector database search or a newly trained embedding model.
- Graph trials use the 939 frozen Sol links, verified after writing through `/associate`. Expansion runs with scope checks and the existing result budget. Vector plus relation scoring keeps the relation weight. Preservation is a separate diagnostic at the end of each history, adding 0.25 times the difference between each real decay score and its age-only counterpart. There is no read reinforcement. Do not equate this with enabling the full relevance weight.
- Ranking connected memories higher added 21 citations in five over explicit context alone (+6, +5, +3 and +7 by topic). Across 80 questions, 22 gained evidence and two lost a citation in five. The losses were both A02 target-binding probes. One lost its only first-five hit. Both kept evidence in ten. First hits rose from 39 to 41 without displacing any correct first result. Expanding alone instead reached 107 citations and displaced two of the 39. Combining preservation and expansion reached all 80 questions in ten but recovered all sources for just 24, down from 33 with preservation alone. The preservation effect depends on a previously selected graph and warrants a fresh held-out trial before a default change.

### Contrast set

I wrote 25 focused queries against the same 25 synthetic memories. Five everyday cases deliberately exercise ambiguous words. The remaining groups cover non-English queries, actual preferences, coding questions and repeats of those coding questions with explicit hints. The six query languages are English, Spanish, French, German, Japanese and Portuguese. This is a regression set with close text matches, not a general multilingual benchmark.

| First hits out of five | Everyday | Multilingual | Preferences | Coding | Coding with hints |
|---|---:|---:|---:|---:|---:|
| Stock | 1 | 5 | 5 | 4 | 4 |
| Explicit context | 5 | 5 | 5 | 5 | 4 |

The five explicitly hinted queries retained **identical ten-result rankings**. The unchanged first-place miss shows an open issue with the strength of the requested style boost. No first-place hit was lost. All 25 had evidence in five after the fix.

## Can the Creative Task suggest better connections?

On 40 preselected synthetic pairs, 24 had an intended relationship and 16 required abstention. I defined the expected labels first. The model saw only the two texts in chronological order and instructions to return an oriented label with supporting excerpts from each. The four independent batches used `gpt-6-luna` in the local Codex harness. No paid API was used for this pilot. The offline VPS tested the accepted predictions with real graph writes and the current Creative Task with the same pairs. The candidate pairs were fixed instead of randomly sampled. Similarities were checked against the actual Qdrant vectors.

The existing [Creative Task](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L336-L457) surfaced seven of the 24 positive pairs, all as generic `DISCOVERED` relationships. It produced no links on the 16 negatives. In particular, its possible low-similarity contradiction mistake did not occur on this sample.

Luna suggested the expected types on the 24 positives and abstained on all negatives. Requiring exact source quotes rejected four proposals. Three differed only in capitalization. One replaced the German article “Der” with “El”. With the same predictions, allowing only capitalization differences and then copying the original matched spans restored three links. The VPS read back all 23 correct links, including eight derivations, eight corroborations and seven contradictions. No negative pair received a link. The German misquote remained rejected. Requiring a quote verifies that the excerpt exists. Its meaning still needs evaluation.

This test supplied the candidates and constrained all valid links to point from newer to older. It says little about candidate discovery, reverse directions, harder real histories, or gains in downstream recall. Leave automatic writes disabled. The useful next test would ask a verifier to reject false links among naturally occurring candidates, including cases with no relation, and check whether evidence actually reaches the reader.

## Reproduction and limits

The VPS used [public core afb717f](https://github.com/verygoodplugins/automem/tree/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb) and `BAAI/bge-small-en-v1.5`. The core fix is based on `ede8c7b`, whose only differences from this pin concern a reclassification script and its tests. The VPS simulated removing free-text triggers by passing an empty query **only to the two context helpers**. The real search saw the unchanged text. The revised core implementation removes those query inputs entirely. The main runs validated type sources, stored counts, embedding digests, controls before and after each sweep and first-pass scores against the earlier receipts. Public fixtures carried no answer key. No scoring involved answer generation.

The [MemOps rows](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/neutral-recall-20270101/memops.csv) and [contrast rows](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/neutral-recall-20270101/synthetic.csv) store one character per rank. `X` means a cited turn and `.` means another result. The [pair decisions](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/neutral-recall-20270101/pairs.csv) include the original model quotes and the source spans that passed verification. Empty verified spans mean no relationship was stored in the proposed pipeline.

| Topic | Context sweep | Graph sweep |
|---|---|---|
| A02 | `0d79705f8515243f` | `1191ad8f954366a5` |
| B01 | `0693ca48e66bbdd1` | `b9342ac1e9618e23` |
| C10 | `d6e4b8862cc8fc68` | `c39b12401f5f6ca5` |
| D05 | `91e2ef27bd62d3fc` | `e16a8e5050df40b7` |

The synthetic contrast job was `5886b244e03bad62`. The two pair jobs were `7c7545c9c24eadeb` and `c13d191606b1aba1`. All 11 jobs passed and cleaned up.
