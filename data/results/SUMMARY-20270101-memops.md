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

Use the longer histories as a regression check. Before trying more global weights, test whether repeated access or links can preserve older evidence among memories of similar age. A useful change should recover more cited turns without costing first-result hits or leaving additional questions without evidence.

[Full results by topic, operation, state mode and delay](../../experiments/memops/results.md) · [Method and reproduction](../../experiments/memops/README.md) · [Scout issue #108](https://github.com/verygoodplugins/automem-evals/issues/108)
