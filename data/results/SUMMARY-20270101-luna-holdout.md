# Do better classifications and selective links improve recall on new histories?

**Keep automatic link creation experimental. Test the confidence weight before replacing regex classification to improve retrieval.** On unseen MemOps topics, using Luna for every turn brought ten more cited memories into the first five results. Removing the influence of classification confidence gave back nine of those ten in aggregate with no extra model calls. The additional relationship bonus contributed one more citation overall and displaced three good first results.

## What reached the reader

The same 80 questions cite 241 source turns. “First” counts questions whose first result is cited. “Sources” counts cited turns in five results. “Any” and “All” count questions with at least one or every cited turn. “Lost first” compares the four classification rows with the current classifier, and each graph row with Luna alone. The timings are the median of four VPS pass medians in milliseconds, including the five held-out queries per topic and excluding query embedding and provider calls. Pass order and separate jobs make them unsuitable for claims about speed.

| Condition | First | Sources in five | Any in five | Any in ten | All in ten | Lost first | ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current regex + Luna | 32 | 99 | 65 | 75 | 29 | 0 | 52.4 |
| Current with confidence off | 34 | 108 | 65 | 75 | 29 | 1 | 53.6 |
| Luna only | 34 | 109 | 66 | 75 | 30 | 1 | 67.7 |
| Luna with confidence off | 34 | 108 | 65 | 75 | 29 | 1 | 63.9 |
| Current Creative Task | 32 | 102 | 62 | 75 | 29 | 5 | 60.1 |
| Current logic on the 480 pairs | 32 | 106 | 67 | 77 | 30 | 3 | 56.9 |
| Link all 480 pairs | 31 | 102 | 65 | 77 | 33 | 3 | 57.5 |
| Rotate the 61 accepted links | 33 | 107 | 66 | 75 | 30 | 1 | 58.6 |
| Luna’s 61 links | 33 | 110 | 69 | 77 | 32 | 3 | 58.8 |
| Expand Luna’s links only | 34 | 108 | 65 | 76 | 31 | 0 | 69.9 |
| Preserve and expand Luna’s links | 33 | 108 | 69 | 77 | 32 | 3 | 60.6 |

### The ranker rewards confidence

Luna changed the type on **665 of the 1,093 rule matches**. These data provide no independent answer for which type is correct. With the default [confidence weight](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/scoring.py#L299-L309) of 0.05, Luna’s higher confidence adds about 0.017 on average to the confidence component for these turns. For the 80 scored questions, the change in each shared result’s score matched its change in confidence times 0.05 within two millionths. This check excludes the 20 trace questions used to choose candidate pairs. On one such trace (A05, history 4), turn 31’s score changed despite unchanged confidence, so this arithmetic does not explain every returned score.

With `SEARCH_WEIGHT_CONFIDENCE=0`, the two classifiers returned **identical ten-result rankings and scores for all 100 queries**, including the held-out trace questions. The current classifier with confidence off and Luna alone at the normal weight also had the same first-hit outcomes for all 80 scored questions. The rankings support testing how confidence is used before paying to classify every turn. Type still matters to downstream features such as relationship discovery and explicitly requested priority. This isolated comparison says nothing about the usefulness of type for those tasks.

At the normal weight, 12 questions gained first-five evidence with Luna and two lost it. The net changes across the four topics were +3, +3, 0 and +4. Three first hits were gained and one was lost, a D14 update question that also failed with confidence turned off. There was no change in how many questions had evidence in ten results. A broader confidence test should check both multilingual questions and direct lookups before recommending a new default.

### More links did not reliably help

The 61 relationships accepted by Luna included 40 corroborations, 14 derivations and seven contradictions. With Luna-only classification fixed, giving connected memories more weight improved the first five for six questions and hurt five. The net changes were −1, −1, +4 and −1 by topic. The first result improved twice and regressed three times. No extra context was used.

Two previously missed questions gained evidence in ten. Both asked which interpretation of a reflection applied, on A05 and D14. The first cited turn arrived at ranks seven and six. Linking every candidate recovered the same two questions. This leaves the value of the verifier’s labels open. Using every pair also dropped three correct first results and reduced total sources in five by seven.

The standard Creative Task made 755 generic `DISCOVERED` links from one seeded sample per history. Its preservation bonus recovered 102 sources in five, compared with 110 for the selective policy and 109 with no links. On exactly the same 480 candidates that Luna saw, the existing rules produced 239 generic links and recovered 106 sources in five. The number of links, the candidate set and the selection policy all affect this comparison.

A descriptive bootstrap resampled all 20 histories together with their own follow-ups 5,000 times. The middle 95% of the net change in sources found in five was +5 to +15 for Luna classification and −6 to +8 for adding the 61 links. Only four topics were represented, so these ranges cannot establish performance on new topics.

### A correct quote can still support a bad link

I inspected all seven proposed contradictions. Two lack support. In one, a plan for the May exam session was treated as incompatible with a later date in May. In the other, the managers belonged to different departments. A further two examples described a box being closed and a unit being renumbered. A system should retain those earlier facts as history when a later state replaces them. The 61 links were kept unchanged for the comparison.

This is a reason to require agreement about the subject, scope and effective time before an inferred contradiction could affect stored facts. The reported graph trials never let a proposed relationship retire a memory. I would stop short of enabling automatic typed writes.

## What the tests can establish

The [earlier run](SUMMARY-20270101-neutral-recall.md) identified two ways an unrelated coding assumption could affect retrieval. This follow-up holds explicit coding context constant in every condition. The [core change](https://github.com/verygoodplugins/automem/pull/384) leaves normal lexical, semantic and graph retrieval intact.

### Held-out histories

The four previous topics were A02, B01, C10 and D05. Before scoring, I took the first other eligible topic alphabetically in each family of the [pinned public MemOps release](https://github.com/MemTensor/MemOps/tree/312af65e2c7b6d1b70f062ffa8b4cde32aaf6f35). Every topic needed five operations with complete evidence mappings, 50 conversations per history and 25 distinct question IDs within their records. That selected A05, B04, C11 and D14. None of the 20 complete histories matched a previous history. Some wording recurs across the dataset, including 41 individual turns that also appeared in the earlier sample.

The [adapter](../../experiments/memops/prepare.py) mapped source quotes to user turns. I kept its state changes and fixed reflections in every arm. I removed annotated links and all tags indicating a memory’s role. Classifiers saw a single user turn at a time. Pair selection used only user text and conversation dates. The relationship verifier received only an ordered pair of texts. The question and answer key played no part in those decisions. Only the local scorer saw the gold IDs.

There were 100 questions. As in [the writer comparison](SUMMARY-20270101-memops-writers.md), the first question per history was held out. The remaining probes share histories, so 80 questions are not independent replications. Each query returned ten distinct memories. A citation counts once per question. First hits, first-five coverage and complete evidence all use the same ten-result list. This measures evidence retrieval. No answer model or judge ran.

### Classification

I sent each of 5,398 public user turns through the actual `gpt-6-luna` API once, using [core’s prompt and request settings](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/classification/memory_classifier.py#L77-L183). Both policies replayed the same response for every turn reaching the model. The current policy used the existing regexes first. For the other policy only the pattern table was emptied. The VPS read back every type and confidence after ingestion. The one out-of-vocabulary response, `Opinion`, was normalized by the core classifier code to `Context` at 0.5 before replay in both conditions. No provider retry was needed.

On the 1,093 rule matches, current classification averaged 0.622 confidence. Luna averaged 0.965. A score of 0.965 is a model output, not measured reliability. In particular, Luna replaced 119 `Habit` classifications and 79 `Pattern` classifications with `Context`. We have no ground-truth memory types for these histories.

For the [separate contrast set](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/contrast.csv), I assigned expected types to nine situations before inference and wrote versions in six languages. A single shuffled local Codex batch used `gpt-6-luna`. There were no paid calls for these synthetic texts. This small, deliberately targeted exercise used a batched prompt and has only nine independent situations. The rules fired on six English examples and one each in Spanish and Portuguese. Current classification matched 50 of 54 intended types. Luna alone matched 54. The four misses were “picked up” interpreted as a decision and “favor” interpreted as a preference in three languages.

### Relationships

On the isolated VPS, BGE small first embedded each user turn. For each history, I sorted pairs from different conversations by descending cosine similarity, disallowing repeated endpoints until I had 24 pairs. No reflection was eligible. The local harness resolved the returned indexes back to checked public inputs. It asked Luna whether the newer statement directly supported, depended on or contradicted the older statement, allowing abstention. Each accepted proposal needed a supporting excerpt from both texts. All 61 proposals matched exactly. None needed capitalization repair. The other 419 pairs were left alone.

For a fair comparison with no links, all graph arms use the same Luna-only classifications. Each starts from an empty link set. The [current Creative Task](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L336-L457) took one reproducibly sampled set of up to 30 eligible user turns per history after the standard decay pass. Its production sample order is random. The same-pair control ran the existing classifier on each of the 480 candidate pairs, outside the ordinary eligibility filter. This separates who gets considered from which links get accepted. The all-pairs control attached a generic link to every proposed pair. The rotated control moved each end of every accepted link within its conversation, keeping the count, dates and degree distribution fixed.

The VPS checked the pair similarities against stored vectors, verified graph writes, ran actual decay, subtracted each memory’s score without links, and used a weight of 0.25 for just that difference. This preserves the usual search recency and isolates relationship preservation from access reinforcement and age-based decay. Link count affects this score regardless of label or direction. Separate expansion rows use the same ten-result cap and respect scope. No production settings were changed.

### Verification and costs

The VPS ran [public AutoMem `afb717f`](https://github.com/verygoodplugins/automem/tree/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb) with `BAAI/bge-small-en-v1.5`. The tested [explicit-context behavior](https://github.com/verygoodplugins/automem/pull/384) was simulated by withholding the query only from the two profile helpers. Both passes used the actual unmodified text for search. The local scorer compared job IDs, script and fixture digests, embedding digests, read-back counts, model identity and repeated ranks and scores. No fallback embedding calls occurred. These are exploratory measurements from a fixed order of runs and one choice of graph sample.

| Public Luna calls | Requests | Estimated USD | Median Mac request time |
|---|---:|---:|---:|
| Turns the current classifier sends to Luna | 4,305 | $0.1146 | 810 ms |
| Turns normally handled by a regex | 1,093 | $0.0300 | 813 ms |
| Relationship decisions | 480 | $0.0208 | 818 ms |

Total estimated usage for this follow-up was $0.16545. The estimates use the campaign’s rates and returned token counts. The budget guard reserved the higher cache-write price for all inputs. Including earlier calls, the guard accounted for $0.35625 against the $1 cap, with an estimated $0.30810 of usage. No credentials were provided to the VPS or the PR checkout. The API requests ran concurrently on the Mac and were replayed on the VPS. Request times are separate from recall latency.

The [per-turn classifications](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/classes.csv), [candidate decisions](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/pairs.csv), [graph edges](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/edges.csv) and [retrieval results](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/probes.csv) are sufficient to recount policy changes, graph counts and retrieval outcomes. `X` marks a cited turn at that rank. Dots mark other results. Indices are local to each history. The tables omit raw public histories, credentials and model transcripts.

The candidate-selection job was `bdc116f11fd26ba9`. All nine VPS jobs passed cleanup.

| Topic | Regex + Luna job | Luna + graph job | Stored | Eligible for standard Creative Task |
|---|---|---|---:|---:|
| A05 | `cbdba4438c6cca7f` | `b6386f9d2a978bf4` | 1344 | 573 |
| B04 | `f27da71788fb4f6b` | `7d66272f27384503` | 1398 | 605 |
| C11 | `95071902cd44d5a8` | `2888abc46778b98a` | 1302 | 575 |
| D14 | `dcc9cc54179069cc` | `e71e0fde4bb552d1` | 1358 | 630 |
