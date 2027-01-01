# Does weighting stored relevance improve MemOps retrieval?

**Keep `SEARCH_WEIGHT_RELEVANCE=0.0`.** On a sample of 100 questions over 20 long histories, the [proposed 0.25 default](https://github.com/verygoodplugins/automem/pull/300) left 13 questions without any cited evidence in the first ten results. At zero, all 100 had some evidence. This tests the setting on [core e8e556f](https://github.com/verygoodplugins/automem/tree/e8e556f56d9bf0df74f6a446cd594076a1027c9e), using the same result budget throughout.

In one A02 question about who to contact at work, the update saying a colleague had left fell from third to sixth. A recent discussion of social media guidelines moved from eighth to second. A reader given the first five results would have missed the correction.

## What changed after decay

Each [MemOps](https://github.com/MemTensor/MemOps/tree/312af65e2c7b6d1b70f062ffa8b4cde32aaf6f35) question cites specific conversation turns. A turn cited by two questions counts once for each. The 100 questions cite 359 turns this way. We checked the first result and the first five and ten entries of the same ten-result response. Better and worse count questions that gained or lost cited turns in the first five.

| Weight | First result cited | Cited in first five | Better / worse | Any evidence in ten | All evidence in ten |
|---|---|---|---|---|---|
| 0.00 | 45 | 156 | — | 100 | 33 |
| 0.05 | 45 | 145 | 2 / 13 | 100 | 32 |
| 0.10 | 44 | 141 | 3 / 18 | 99 | 31 |
| 0.20 | 35 | 121 | 1 / 33 | 95 | 25 |
| **0.25** | **32** | **110** | **0 / 41** | **87** | **20** |
| 0.35 | 21 | 91 | 0 / 51 | 81 | 19 |

All four topics lost evidence at 0.25. The 41 losses included 20 of 56 current-state questions and 21 of 44 historical questions. The loss extended beyond the first five results. Coverage of the 359 citations in ten results fell from 231 to 162.

## Why the short test missed it

The first 25-question pilot put only 60 turns in five histories. Each ten-result lookup could see most of its history. Even 0.35 cost just one cited turn in the first five after decay. Extending those same histories to 50 conversations each cost 19 at that weight. Three additional topics reproduced the direction.

AutoMem [adds a weighted stored score](https://github.com/verygoodplugins/automem/blob/e8e556f56d9bf0df74f6a446cd594076a1027c9e/automem/utils/scoring.py#L298-L310) alongside its existing recency and query match signals. The [decay pass](https://github.com/verygoodplugins/automem/blob/e8e556f56d9bf0df74f6a446cd594076a1027c9e/consolidation.py#L229-L282) calculates that score independently of the question. Before decay the stored component was zero. In these raw histories, importance and confidence were uniform, reads did not reinforce memories, and there were no explicit edges. That made age the main distinction.

At 0.25 the 152 turns entering the first five results had a median age of 3 days. The ones leaving had a median age of 31 days. After another 30 simulated days without access, raw scores narrowed from 0.184–0.555 to 0.180–0.249 as many hit the importance floor. The gap shrank to 145 versus 156 citations in five, with two questions gaining and 13 losing.

## Did associations help?

In a separate A02 comparison, both copies had the same five validity changes and two reflections supplied by annotations. One copy also had ten explicit links. All 14 connected memories received higher stored scores. At 0.20, links improved the first-five count from 29 to 33. With links and the weight off it was 36. Weights of 0.05 and 0.10 reached 37, but both reduced first-result hits and evidence in ten. We did not test 0.25 in this smaller comparison.

This control isolates adding edges with the writer held fixed. No graph expansion or automated writer was tested. The reference citations may include superseded turns or omit useful derived memories. Treat these results separately from the raw histories.

## Scope and next decision

This is a **retrieval diagnostic**. It measures access to cited user turns. It cannot say whether an agent answered correctly, successfully forgot something, or could have used other evidence. The sample covers four structurally compatible topics with local BGE embeddings and synthetic time. Real memories can differ in importance, access and connections. No paid judge was used.

[Full results by topic, operation, state mode and delay](../../experiments/memops/results.md) · [Method and reproduction](../../experiments/memops/README.md) · [Scout issue #108](https://github.com/verygoodplugins/automem-evals/issues/108)

## Isolating relationship preservation and prior access

**Keep the global weight off. Test the link bonus with agent-written associations next.** Giving credit only for the extra score from existing links raised the first-five count from 119 to 136 of 259 citations. First-result hits rose from 36 to 41 out of 80, with five gains and no losses. Fourteen questions gained cited turns in the first five. No question lost any by count, although one cited turn was exchanged for another. All four topics improved.

For each of 20 histories, the first question supplied five simulated prior reads. We held those 20 questions out of the score. That leaves 80 follow-ups, so these results have a different denominator from the original experiment. All conditions used the same 5,432 memories, including five annotated reflections, 20 validity changes and 34 edges. The edge annotations provide a favorable test of relationship preservation. An agent may write fewer, noisier or different links.

The experimental calculation starts with what each memory would score at its own age without links or a prior read. We subtract that value from the score with links, prior access or both. This removes the baseline advantage of recent memories. Age can still affect the size of the bonus through multiplication, the floor and the cap. AutoMem's ordinary recency signal stays on. We simulated last access at the end of the history and left it unchanged for the 30-day repeat. These are experimental scoring variants on the pinned core commit. The current environment setting alone cannot enable them.

| Topic | Weight off | Links only | Prior reads only | Matched control reads | Links and reads |
|---|---:|---:|---:|---:|---:|
| A02 | 26 | 32 | 33 | 27 | 34 |
| B01 | 34 | 36 | 31 | 33 | 32 |
| C10 | 35 | 40 | 33 | 39 | 37 |
| D05 | 24 | 28 | 28 | 27 | 31 |

Counts are cited turns in the first five immediately after decay. All bonuses use 0.25. For the control, we excluded the first ten results and chose five other memories as close in time to the reads as possible. The median time difference was two minutes. These nearby memories can also be relevant.

Prior access alone gained six citations, compared with seven for the matched control. It found 18 more citations to previously seen turns but lost 12 citations to other turns on net. The gain varied by topic. After 30 days it reached 125 versus 120 for the control. At that later point combining links and reads reached 131, slightly above 129 for links alone. This is a reason to keep testing access separately before changing defaults.

### Complete comparison

`off` is the zero-weight control. `age` uses the stored score with no prior read or relationship bonus. `stock` includes the existing relationship preservation, and `full` also includes simulated reads. `links`, `access`, `placebo` and `both` use only the extra credit described above. Better and worse count questions against `off` within each age. Cited counts measure source turns. Hit, any and all count questions.

| Days idle | Component | Weight | Hit at 1 | Cited in 5 | Cited in 10 | Any in 10 | All in 10 | Better / worse in 5 |
|---|---|---|---|---|---|---|---|---|
| 0 | off | 0.0 | 36 | 119 | 177 | 80 | 31 | 0 / 0 |
| 0 | age | 0.25 | 26 | 87 | 126 | 71 | 18 | 0 / 29 |
| 0 | stock | 0.25 | 31 | 102 | 140 | 75 | 23 | 10 / 24 |
| 0 | links | 0.25 | 41 | 136 | 190 | 80 | 34 | 14 / 0 |
| 0 | access | 0.25 | 36 | 125 | 177 | 80 | 28 | 15 / 9 |
| 0 | placebo | 0.25 | 36 | 126 | 187 | 80 | 33 | 9 / 3 |
| 0 | both | 0.05 | 35 | 126 | 180 | 80 | 32 | 8 / 1 |
| 0 | both | 0.25 | 39 | 134 | 187 | 80 | 33 | 20 / 9 |
| 0 | full | 0.25 | 32 | 112 | 149 | 75 | 25 | 13 / 19 |
| 30 | off | 0.0 | 36 | 119 | 177 | 80 | 31 | 0 / 0 |
| 30 | age | 0.25 | 37 | 111 | 169 | 80 | 30 | 1 / 9 |
| 30 | stock | 0.25 | 37 | 117 | 172 | 80 | 30 | 7 / 9 |
| 30 | links | 0.25 | 39 | 129 | 184 | 80 | 32 | 9 / 1 |
| 30 | access | 0.25 | 36 | 125 | 178 | 80 | 31 | 6 / 0 |
| 30 | placebo | 0.25 | 36 | 120 | 179 | 80 | 31 | 1 / 0 |
| 30 | both | 0.05 | 36 | 126 | 179 | 80 | 31 | 7 / 0 |
| 30 | both | 0.25 | 39 | 131 | 185 | 80 | 33 | 10 / 0 |
| 30 | full | 0.25 | 38 | 122 | 174 | 80 | 30 | 10 / 8 |

The four VPS jobs were A02 `47fd0236ac3b658f`, B01 `4860b11c3ca7f258`, C10 `e30ac9dc93b54715` and D05 `8159df0bf04199c7`. All passed, used BGE-small without fallback and cleaned up. The new smoke command also reproduced the original pilot in `38b556efda4cd589`. No judge was used.

Every opening and closing zero-weight ranking matched at each delay. Three score comparisons involved current-state IDs that could be reached via different [superseded memories](https://github.com/verygoodplugins/automem/blob/e8e556f56d9bf0df74f6a446cd594076a1027c9e/automem/api/recall.py#L2462-L2470). We checked bounds on those three score changes and exact score changes within rounding for the rest. All returned IDs count toward retrieval.
