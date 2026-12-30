# Does an extra writing instruction help preserve relationships?

**Keep the current instructions.** In 12 short design conversations, all four writers already retained every stated assignment, explicitly left undecided work unassigned and linked the decisions to the correct support notes. Both groups retrieved complete evidence for 64 of 64 indirect questions. Direct lookups varied in opposite directions between pairs. Adding a global instruction would consume prompt space without a demonstrated benefit here.

The [previous test](SUMMARY-20261230-writer-probe.md) changed what the source text said. This test held the source text constant and changed only the writing instructions. The results are compatible. Preserving a fact can matter a great deal even when an extra reminder to preserve it adds nothing.

The decision rule was to require consistent gains with no invented assignments or direct regressions before recommending a change.

## What changed

Four independent Codex writers each received the same 12 [fictional conversations](../../experiments/writer_guidance/observations.json) and three prior records per project. One pair received the conversations in the order shown. Another pair received them in reverse. Each pair had one writer using [a summary of the storage rules and the shared exercise instructions](../../experiments/writer_guidance/instructions.txt) and one with this additional paragraph.

> When a relationship is explicitly stated, preserve it in the memory text. Name both sides and say how they are connected. Keep uncertainty explicit and avoid inferring relationships from proximity.

Writers received no retrieval questions, scoring key or previous results. Each wrote one decision per conversation. They could choose links to two service contacts and a rejected option. The exercise supplied the recalled records, available link types, decision type, tag and importance. This isolates writing during a settled decision. It does not test whether an agent would remember to store something, retrieve the right candidates or make associations without prompting. The original baseline uses the relevant parts of the AutoMem skill, version 1.2.0. The public prompt templates summarize the installed skill excerpts. The replay uses the exact frozen outputs. No live personal memories or installed instructions changed.

## What the writers retained

I read the [48 decisions and proposed links](../../experiments/writer_guidance/decisions.json) against the conversations before replay. The eight explicit decisions each name two assignments. Every writer preserved all 16. In the four deliberately incomplete decisions each writer kept the split open. Across both groups, all 48 decisions linked to both support notes with RELATES_TO and to the rejected option with PREFERS_OVER. These links indicate that both services are relevant. The wording of the decision tells the reader which service does which job.

For example, Mosaic sends abuse reports to Reef and appeals to Cliff. A separate note says Lynx handles incidents for Cliff. A caller asking about appeals needs the decision and the Cliff contact. The current and expanded instructions both preserved that association. Across 24 decisions per group the current writers used 701 whitespace words and the guided writers used 678.

## What reached the reader

Each store contained 36 prior memories, 12 new decisions and 36 explicit links. We kept insertion order and IDs constant and sorted equivalent link requests. The [questions](../../experiments/writer_guidance/queries.json) were withheld from writers. Each service assignment was probed by name and in other words. Every project also had two direct service contact questions and one provider decision question.

| Complete evidence within paired limit | Current, first pair | Guided, first pair | Current, reversed pair | Guided, reversed pair |
|---|---:|---:|---:|---:|
| Named workload | 16/16 | 16/16 | 16/16 | 16/16 |
| Paraphrased workload | 16/16 | 16/16 | 16/16 | 16/16 |
| Direct service contact | 22/24 | 21/24 | 19/24 | 22/24 |
| Provider decision | 12/12 | 12/12 | 12/12 | 12/12 |

The first result, including inline links, supplied the decision and correct contact for every indirect question. In a separate diagnostic we removed inline text after retrieval and repacked the same five top-level results. Complete evidence fell to 6/64 for current writers and 2/64 for guided writers. This shows which part of these responses carried the answer. It does not measure a server with graph support disabled.

For direct contacts, the guided writer lost Cliff in the first pair and gained Dune, Slate and Fern in the second. In the Cliff case an unrelated 29-word decision ranked first and crowded out the five-word contact at a 33-word paired allowance. At a fixed 100 words both writers in that pair scored 22/24. The reverse pair scored 20/24 and 22/24. The first-position count for provider decisions moved from 8 to 10 in one pair and from 9 to 5 in the other. The exact wording can change rankings even when the underlying facts and links match.

## Limits and verification

The scoring protocol specifies five top-level results including inline evidence and a maximum of 100 whitespace words. For the primary comparison the reader repacks each pair at the smaller of the two observed word counts for that query. Total packed words were 12,647 under current instructions and 12,701 with guidance. Both had the same per-question ceilings. Whole segments can leave different amounts of unused space. This is a word proxy for reader context. We measured neither tokenizer cost nor generated answer accuracy.

These are two writers per condition on the same small set of explicit, settled decisions. The indirect questions reached the ceiling. The result cannot rule out a benefit for long, implicit or interrupted exchanges. No production prompt change is justified by this sample.

The [replay](../../experiments/writer_guidance/replay.py) used the [pinned AutoMem build](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d) on isolated FalkorDB and Qdrant stores with BAAI/bge-small-en-v1.5, 384 dimensions. The worker used batch writes and explicit associations, with no background enrichment, simulated access writes, extra expansion or custom reranking. All 272 requests per run had vector matches with identical query vector digests across stores. No embedding fallback or paid scoring was used. Job `6cdbed1bf48e0c06` and repeat `4c82299d1c8378b6` passed and confirmed cleanup. All recorded packets and metrics were identical. The second run replays the same decisions and adds no independent writer evidence.

To reproduce from the repository root, generate the two lab inputs and the four local writer packets in a temporary directory. Review trial.py and trial.json before submitting only those two files under the [lab procedure](../../experiments/lifecycle90/README.md). The [scorer](../../experiments/writer_guidance/score.py) accepts a locally watched receipt.

```sh
out=$(mktemp -d)
python3.12 -B experiments/writer_guidance/replay.py "$out"
python3.12 -B -m unittest discover -s experiments/writer_guidance
python3.12 -B experiments/writer_guidance/score.py "$HOME/.local/share/automem-bench/receipts/6cdbed1bf48e0c06.json"
```
