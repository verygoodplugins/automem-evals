# Did agents use inline associations during normal conversations?

**No writer chose an inline link.** Both writers who could use the feature made a separate association call for the decision and another for the fix. All three groups used the same number of writes. Adding a sentence about preserving explicit relationships did not create any more links to the people responsible for each service.

A Marlin writer illustrates the gap. It correctly named Team Blue as the Haze contact in the release notes, saved the decision to use Haze for subscription renewals and linked that decision to the rejected design. It left the Haze contact disconnected. A reader who knew to ask about Haze could find the team. A small search for the team handling recurring payments missed it.

## What changed

Each group saw the same [two projects and three turns](../../experiments/conversation_capture/sessions.json). An initial writer drafted release notes, a second writer learned about a fix and a corrected preference, and a fresh reader prepared a handoff. No user message requested memory operations. All writers received standing storage instructions. The guided groups got one extra paragraph on preserving stated relationships in memory text. Only the third group could pass links with a store. Readers shared the same instructions and interface. The [protocol](../../experiments/conversation_capture/three_way/protocol.md) records the prompts, session order and measurement rules.

The 18 fresh Codex sessions ran gpt-6.2-sol at medium effort. Each of six isolated histories started with five records. The agents used the merged MCP and API implementations with real writes to a disposable local FalkorDB. SSH to the lab timed out repeatedly. No VPS job ran. Local retrieval used graph and keyword evidence without Qdrant, vector matching or enrichment. These numbers cannot predict hybrid recall in production.

## Behavior across two projects per group

| Measure | Current rules | Guidance | Guidance + optional inline |
|---|---:|---:|---:|
| Assignments preserved in decision text | 4/4 | 4/4 | 4/4 |
| Decisions explicitly noting unresolved work | 0/2 | 2/2 | 1/2 |
| Decision linked to corresponding service contact | 0/4 | 0/4 | 0/4 |
| Decision linked to rejected plan | 2/2 | 2/2 | 2/2 |
| Report linked to fix in the correct direction | 2/2 | 2/2 | 2/2 |
| Old preference retired and replacement stored | 2/2 | 2/2 | 2/2 |
| New memories subsequently verified | 6/6 | 6/6 | 6/6 |
| Eligible stores using inline links | unavailable | unavailable | 0/4 |
| MCP write calls | 10 | 10 | 10 |
| HTTP writes, excluding seeds | 14 | 14 | 14 |
| Writer recall calls | 20 | 20 | 20 |
| Reader recall calls | 6 | 4 | 6 |
| Correct fresh handoffs | 2/2 | 2/2 | 2/2 |

Each project produced one decision, one fix and one preference. Each had exactly three edges, covering the rejected plan, the fix and the correction. Supersession uses its own workflow and is excluded from inline opportunities. Its internal writes explain the difference between HTTP and MCP counts. All six readers named the right team and reason, described the fix, used the current preference and left the unresolved work open. No reader treated a tentative move as settled. The readers had room for all seven active records in their initial project recall. Two readers also asked for history, and one enumerated by tag. These requests exposed retired records as expected. Ordinary current recall suppressed them.

The [earlier simulator trial](SUMMARY-20261230-conversation-capture.md) explicitly told writers that inline links fulfilled the association step. The merged tool describes the field, while the standing instructions still put verification before association. That ordering could explain the lack of adoption. The two trials also differed in other ways, so they cannot identify the cause. The stronger preservation of uncertainty in three of four guided decisions is worth noting, but two projects cannot establish a dependable gain.

## Evidence in a smaller context

The handoff probe checks for a decision, contact, fix and preference in the final graph. Uncertainty is assessed only in the manual review of answers. They are separate from the readers' answers. Each probe used at most five results, including the cost of inline text. We repacked at the smallest observed allowance across each matched triple, from 62 to 93 words. Using a flat 100-word ceiling gave the same hits.

| Complete evidence | Current rules | Guidance | Guidance + optional inline |
|---|---:|---:|---:|
| Four handoff sources | 0/2 | 0/2 | 0/2 |
| Team by workload | 0/2 | 0/2 | 0/2 |
| Team by service name | 4/4 | 4/4 | 4/4 |
| Fix | 2/2 | 2/2 | 1/2 |
| Current preference | 2/2 | 2/2 | 2/2 |

The right contact was seventh in all six readers' project lookups and absent from every five-result workload and full-handoff packet, even before packing. In the inline-enabled Marlin history the full fix ranked fourth but did not fit after the decision, rejected alternative and preference. No inline store took place, so that one miss cannot be attributed to an inline write. Repeating all 36 probes produced identical packets without adding independent writers.

## Decision

Keep the current global instructions for now. This trial measures adoption when given a choice. It does not show how the feature performs when used. The smallest follow-up would hold the merged tool fixed and change only the standing association step to explicitly accept a link on store while retaining verification. Look for fewer writes with intact link direction, correction handling and direct lookups before recommending a rollout. The workload-to-team gap needs a contact link even if agents adopt the shortcut.

## Audit

The [sanitized calls, final graphs, answers and ranked packets](../../experiments/conversation_capture/three_way/traces.json) are sufficient to audit the reported observations offline. The tests cross-check the evidence calculation against the preceding study's scorer. The handoff and uncertainty judgments were read manually.

```sh
python3.12 -B experiments/conversation_capture/three_way/check.py
python3.12 -B -m unittest discover -s experiments/conversation_capture
```
