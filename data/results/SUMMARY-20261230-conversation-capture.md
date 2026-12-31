# Will an agent write and link memories during ordinary work?

**Yes in this small trial.** The agents followed standing memory instructions while drafting release notes and internal handoffs. No user request asked them to save or associate anything. Both workflows captured the right facts and links across two fictional projects. Allowing a store request to include associations saved four write calls across the two histories. The traces preserve tool behavior. The final answers were checked manually and were not retained, so we cannot independently score answer accuracy.

## What we tested

Each [project](../../experiments/conversation_capture/sessions.json) started with a preference, an alternative design, two service contacts and a bug report. The initial conversation settled a design but left another issue open. A later one supplied a bug fix and reversed a preference. A third agent had to prepare a handoff without access to the earlier conversations. Each conversation ran in a fresh context. Twelve agent sessions covered two projects, two tool interfaces and three conversations per history.

All agents received the same standing memory instructions based on AutoMem 1.2.0, including session-start recall, triggers, verification and association guidance. The [local simulator](../../experiments/conversation_capture/memory.py) provided recall, store, update, standalone association with batching, and supersession. The combined variant also accepted an optional list of target IDs, relation types and directions on a store. Agents could still use separate calls. The interface description said inline links fulfilled the association step. These were real tool invocations against isolated local files. They did not write to personal memory. This measures behavior under standing instructions. It cannot establish the rate without those instructions or with a different model.

A preliminary pass omitted the permitted relation names. Two of four agents tried RELATED_TO instead of RELATES_TO. One failed request was a standalone batch. The other was a combined store, so the valid memory also failed on that attempt. We discarded those four first sessions, listed the valid types for both groups and restarted with empty experimental histories and the same five seed records. Invalid links should have actionable errors, and a client must be able to retry safely.

## What survived

| Across two projects | Separate calls | Optional inline links |
|---|---:|---:|
| Stated assignments retained | 4/4 | 4/4 |
| Correct assignment-to-service contact links | 4/4 | 4/4 |
| Rejected plans linked | 2/2 | 2/2 |
| Fixes linked from the original reports | 2/2 | 2/2 |
| Corrected preferences with the prior rule retired | 2/2 | 2/2 |
| Memories written and verified | 7 | 8 |
| Separate association calls | 5 | 0 |
| Recall calls including verification | 26 | 25 |
| All tool calls | 38 | 33 |

All agents left the undecided items open. In Marlin, both handoffs named Team Blue for Haze, explained duplicate prevention and the invoice ID retry key, used amount ranges, and did not claim a newsletter migration. In Kestrel both named Team Copper for Wick, cited regional storage and signed URLs, used relative paths and left watermarking undecided. These were manually checked responses. One separate-call writer stored both design choices in a single record. The other three writers used two. This explains why five fewer association calls translated into four fewer writes overall. All four handoff agents requested 20 project results, enough to see the entire seven- or eight-record active history. The caller could recover the answer even without following a link.

The [traces](../../experiments/conversation_capture/traces.json) contain the tool inputs, recalled IDs, store responses and final graphs. The offline tests replay each history from its seed and compare every response and final state. A separate [audit](../../experiments/conversation_capture/check.py) checks link direction, verification and retirement.

## What fits in a smaller context?

A separate VPS replay used the final active memories written by the agents. It omitted retired records and used the existing store and associate endpoints. This was a retrieval check on two different corpora, not a server implementation of the proposed API. We also replayed each corpus without links. For each of eight questions the reader took at most five results, counted complete inline segments and capped all variants at the smallest observed packed word count, at most 100 whitespace words. A full handoff needed the decision, team contact, fix and current preference. Focused questions needed just the relevant sources.

| Evidence within the limit | Separate workflow, links retained | Combined workflow, links retained | Separate records, no links | Combined records, no links |
|---|---:|---:|---:|---:|
| Four handoff sources | 0/2 | 0/2 | 0/2 | 0/2 |
| Who to page | 1/2 | 1/2 | 0/2 | 0/2 |
| Fix | 2/2 | 1/2 | 2/2 | 2/2 |
| Corrected preference | 2/2 | 2/2 | 2/2 | 2/2 |

All four linked full-handoff responses contained the required sources before packing. None retained them all after packing. For the focused Kestrel question, retaining links supplied the contact in both corpora. For the Marlin fix in the combined corpus, the first decision carried extra inline text and the full fix no longer fit. The same scores held at 100 words. This tests complete source evidence. A shortened snippet might suffice for a human or model. The replay used unfiltered topic queries and a fixed clock, unlike the local agents' tagged recall. These samples are too small to attribute a retrieval difference to the interface.

Job `a1767da49df5ee60` used [AutoMem 8e825a9](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d) with FalkorDB, Qdrant and BAAI/bge-small-en-v1.5 (384 dimensions). Four isolated stores held 15 or 16 active records and either 11 or 14 links, or zero for controls. All 32 searches had vector matches, the query vectors matched across stores, and the worker reported no fallback and successful cleanup.

## Recommendation

Try an optional associations field for one new memory and existing targets. Preserve the existing standalone batch operation and supersession behavior. Use explicit direction and a constrained list of types. Validate all targets and types before writing. Make retry behavior safe and return the new ID and a clear per-link outcome if any writes can partially succeed. Keep the verification step. The experiment supports reduced tool overhead. It does not justify a recall-quality claim, nor does it test network latency or transactional guarantees.

## Reproduction

The offline check compares the saved script hash to the historical pin and recomputes the fixture hash. Generation also verifies the worker byte for byte. It uses [the shared source at cd1e0f6](https://github.com/verygoodplugins/automem-evals/tree/cd1e0f6/experiments) so later changes to other studies cannot silently change the worker.

From the repository root, run the offline tests and verify the saved receipt. Use `--generate EMPTY_DIRECTORY` to build the synthetic worker and public fixture for the [lab procedure](../../experiments/lifecycle90/README.md).

```sh
python3.12 -B -m unittest discover -s experiments/conversation_capture
python3.12 -B experiments/conversation_capture/check.py --verify experiments/conversation_capture/vps.json
```
