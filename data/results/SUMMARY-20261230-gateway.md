# Where the 31 missing gateway records went

[Original 90-day pilot](SUMMARY-20261230-lifecycle90.md) · [Experimental selector](../../experiments/lifecycle90/gateway.py) · [Replay instructions](../../experiments/lifecycle90/README.md#gateway-follow-up)

**A targeted second search recovered all 31 original misses within the old word allowance.** Simply keeping the first five results of the wider search recovered one. The benefit depended on the available links and wording. Keep this as an experiment. A default change would require stronger evidence on ambiguous and missing links, natural questions, and the actual client payload.

## Why the first search missed

These are 31 repeated observations of ten gateway records, across days 1, 7, 30 and 90. The original held-out owner and vacancy block hit 9/40. The rank trace reproduced every baseline verdict, stale flag and word count for both original splits.

| Requested results | Original misses whose gateway appears anywhere in that response |
|---|---:|
| 5 | 0/31 |
| 12 | 19/31 |
| 20 | 25/31 |
| 50 | 31/31 |

The [pinned recall code](https://github.com/verygoodplugins/automem/blob/8e825a9df23701c5cfdf587676b86afe43723c6d/automem/api/recall.py#L2221-L2256) normally fetches four vector candidates per requested result before scoring and trimming. Changing the requested depth changes the candidate pool. Of the 31 misses, 23 ranked below 20 by exact cosine over all available sources. In the 50-result response one gateway ranked fifth, one tenth, 27 eleventh and two thirteenth.

For example, the day-90 Atlas question asks whom to page. The source connecting Atlas to Dawn describes traffic routing. It ranked 97th by cosine and 13th after AutoMem scored the larger pool. The permanent fix, database decision, two binder notes and a shift report took the first five positions. All five mentioned Atlas. None connected it to Dawn.

## What changed

The [selector](../../experiments/lifecycle90/gateway.py) uses the caller's current-state query and visible records. For an indirect contact question with one capitalized subject, it checks whether the existing response already has a linked pair or a three-word query phrase containing the subject. Otherwise it retries once at 25 results using the same query vector and filters. It looks for a unique record naming the subject and sharing a second capitalized word with one visible `RELATES_TO` neighbor. It never follows ID-only stubs. It keeps the original first hit and as much of the original prefix as fits alongside that pair. It falls back to the original when the match is ambiguous or too large.

Gold source labels, expected answers, scenario kinds and fixture IDs stay outside the selector. The scorer uses the pilot's exact source texts and includes inline relations. Five top-level results and 100 whitespace words are ceilings. Each individual response also had to fit its own original packed word count. This is a word proxy for reader context. The internal search and transport cost can grow.

## Matched outcomes

| Fixture | Owner and vacancy hits before → after | Direct and history hits before → after | Additional searches | Median extra time per retry |
|---|---:|---:|---:|---:|
| Original development | 40 → 40 / 40 | 128 → 128 / 130 | 0 | — |
| Original held-out | 9 → 40 / 40 | 123 → 123 / 130 | 31 | 19.5 ms |
| Different wording and an unrelated link | 22 → 34 / 40 | 201 → 201 / 210 | 12 | 21.3 ms |
| Further paraphrases and competing named links | 10 → 21 / 40 | 243 → 243 / 250 | 23 | 18.1 ms |

Across 880 paired questions, the final selector made 66 extra searches. It gained 54 complete evidence sets and lost none. All 640 direct and 80 history requests kept the same rows without a retry. The scorer found no complete retired text on current requests. The original 31 recovered cases contained 1,154 words in total versus 1,206 previously. Twenty-seven finished with four rows and four with three. This necessarily displaced other material. The labels only test the required evidence.

On the hardest set, all 11 gains came from three of ten projects. No gains came from the five with a competing named link. Twelve of 23 retries there added work without changing the response. A policy built around capitalization can miss lower-case or multiword subjects and mistake an unrelated shared word for a service. A real user can also ask about an outage without naming the dependency. These repeated templates are not independent samples of real usage.

## What the controls caught

An early wording-based version recovered all 31 but triggered on all 40 direct launch questions in the first extra set. It unnecessarily changed 18 packets. Narrowing the trigger and matching shared names instead of routing and job-title phrases stopped those changes. On a new set of ten projects this version lifted 10/40 to 21/40, but the word “upstream” in a side clause caused 36 unnecessary retries on direct questions and changed 16 result lists. A final literal phrase check eliminated those retries on replay without reducing the gains. The final rule has now seen every fixture. The extra sets are regression controls going forward. They no longer provide a blind estimate of the final rule's generality.

The worker disables access updates, uses a fixed clock, supplied links and an in-process Flask client with cached BGE-small vectors. The median retry times include local selection and exclude query embedding and network transit. A live second API call can reinforce records the caller never sees. Any product trial should avoid that side effect and measure the actual MCP text delivered to the agent. This exercise cannot establish generated answer quality or autonomous discovery of these relationships.

## VPS verification

All jobs used [the same reviewed product revision](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d) with 384-dimensional BAAI/bge-small-en-v1.5, synthetic content, no paid inference, real FalkorDB and Qdrant. The [receipt checker](../../experiments/lifecycle90/gateway_report.py) verifies the final worker and fixture hashes, counts, model, vector matches, paired budgets and cleanup against the original inline baseline `6c00f6207b33dbee`. The rank trace and final policy were rerun with the stricter pilot. The paired results matched the first runs. All listed jobs reported cleanup. No production changes or scheduled runs.

| Run | Job |
|---|---|
| Rank trace | `b9c2528ad698ad9b` |
| Initial rule on original and extra wording | `dc265a845fbec0f7`, `3d0f727450cb41f8` |
| Shared names before literal phrase check | `e1ff01a9ece1b50d`, `6fe34c56a92052f3`, `320644b4d53ee1f8` |
| Final rule on original, extra wording and competing names | `ece96b5317b7c9f7`, `8f64ccc6b93d6fc0`, `a2448d72dce6afb6` |
