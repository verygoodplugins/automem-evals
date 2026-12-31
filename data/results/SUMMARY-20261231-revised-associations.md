# Does asking writers to link decisions to services help the next reader?

**Yes for finding the right team in these two projects.** If someone asks who handles recurring payments, search has to connect the decision to use Haze with the separate note that Team Blue is on call. In the [previous study](SUMMARY-20261231-three-way.md) agents could make those links while saving a memory, but none did. This time both groups had that tool. We replaced the four-step association instructions for half the writers with [the proposed wording](../../experiments/conversation_capture/revised/replacement.txt).

> When storing a memory, include associations to relevant existing memories in the same call whenever possible. Link decisions to the services, owners and dependencies they explicitly concern. Verify the stored memory afterward. Use separate association calls when needed.

I recommend using this guidance for clients that support inline associations, keeping separate calls available and checking verification. These were isolated sessions. The guidance subsequently landed in [MCP #443](https://github.com/verygoodplugins/mcp-automem/pull/443). This comparison tests the combined instruction change. It cannot say which sentence mattered most.

## What the agents did

Two synthetic projects each had two independent runs per condition. In each of eight histories, a fresh agent received a decision, a second received a bug fix and a correction, and a third took over without seeing either conversation. Neither writer was directly asked to save anything. All 24 local sessions completed. The agents used the merged API and MCP tools with isolated graphs, without vector search.

| Across four histories per condition | Current | Revised |
|---|---:|---:|
| Decision and fix stores with inline associations | 0/8 | 8/8 |
| Decisions linked to the correct service contacts | 0/8 links | 8/8 links |
| Rejected option, report-to-fix and corrected preference linked in the right direction | 12/12 | 12/12 |
| New memories found again in the writing session | 12/12 | 12/12 |
| Writes through MCP, including separate association calls | 20 | 12 |
| HTTP writes including preference replacement | 28 | 20 |
| All writer tool calls including reads | 60 | 51 |
| Fresh readers answering all handoff items with ordinary tool access | 4/4 | 4/4 |

The revised writers saved two calls per history. Both groups stored the same number of memories. Replacing a preference still required internal requests. No errors or retries were observed. These counts do not measure token savings or latency.

All eight readers gave the right team, rationale, fix and current convention, and left the open question unsettled. They could read all seven active memories. One revised handoff credited Wick with making the signed URL change, although the user only said the project team made it. Both revised Marlin writers also inferred that the incident led to the provider choice. That is plausible given the stated motivation, but the causal link to that individual report is stronger than the evidence. Each added one more relevant fix link. None of these four extra links earned decision-to-contact credit. No link pointed to the wrong service.

## What fit in a single recall

The VPS replay combined the projects, used vector and graph search, and allowed five results. A hit means the complete required sources fit in the text sent to a reader. These are evidence checks, separate from the live handoff answers. The word ceiling was matched per question and ranged from 86 to 100. As a stricter check we also limited the revised packet to what the current packet actually spent on each question. Every hit and miss stayed the same, using 2,030 revised words against 2,092 current words in that stricter check.

| Evidence within the shared ceiling | Current | Revised | Revised with just the decision-to-contact links removed |
|---|---:|---:|---:|
| Workload → decision and on-call team | 0/4 | 3/4 | 1/4 |
| Named service → team | 8/8 | 8/8 | 8/8 |
| Bug fix | 2/4 | 3/4 | 3/4 |
| Current preference | 4/4 | 4/4 | 4/4 |
| All four sources for a handoff | 0/4 | 0/4 | 0/4 |

The new links accounted for two of the three workload wins. The second Marlin run also linked the fix to Haze, so its contact remained visible even after removing both links from the decision. In the first Kestrel run the contact would have landed at word 96, beyond that question's 91-word allowance.

At a **fixed 100 words**, workload coverage was 0/4 versus 4/4. Fix coverage was 3/4 in both groups, with one win and one loss across the two Marlin runs. In the loss, the current result fit the fix at word 97. The revised decision was ten words longer and the rejected plan appeared twice, once inline and once on its own. Even removing the contact links left only 22 words for a 30-word fix. No other category changed. This is too little evidence to promise that every direct lookup will be preserved.

## Scope and reproducibility

Two projects with the same structure and a single agent model make this a small pilot. The consistent result is that writers used the feature and needed fewer calls. A broader retrieval claim would need less clear-cut cases, such as a service the writer only considered, or two teams with similar names. I would stop here before changing retrieval or increasing the context budget.

The [protocol](../../experiments/conversation_capture/revised/protocol.md), [tool traces](../../experiments/conversation_capture/revised/traces.json) and [offline checks](../../experiments/conversation_capture/test_revised.py) preserve the comparison. VPS jobs [e29e837a0ed1b4cd](../../experiments/conversation_capture/revised/vps1.json) and [64b66d665f0e25c3](../../experiments/conversation_capture/revised/vps2.json) replayed identical inputs on [AutoMem b6cdc47](https://github.com/verygoodplugins/automem/commit/b6cdc476c6315af2d43ceaf74514357139597e77). Each had six conditions of 14 documents and 12 queries. All 72 queries per job matched with BAAI/bge-small-en-v1.5 at 384 dimensions, without fallback. Both jobs cleaned up. The duplicate run reproduced every packet and adds no independent agent samples.
