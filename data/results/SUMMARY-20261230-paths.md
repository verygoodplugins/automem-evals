# Can the graph distinguish two plausible service owners?

**Yes, when the caller names a subsystem and its membership links are reliable.** With two plausible routes, the [experimental selector](../../experiments/lifecycle90/paths.py) retrieved all required evidence for 77 of 80 questions using subsystem names, up from 13. It gained nothing on 80 paraphrases or on the [previous histories](SUMMARY-20261230-gateway.md) with generic links. Keep the experiment in evals. The data does not justify a default change.

## What the graph adds

Consider a request for the person on call for Opal's booking dependency. Opal routes jobs through both Lark and Spiral. Both are linked to booking and payments. Lark is part of booking and related to payments. For Spiral the relationships are reversed. Matching “booking” against every neighboring record finds both services. Following the membership link distinguishes the two. Asking about payments should reverse the choice.

We wrote these relationships explicitly using [AutoMem's existing relationship types](https://github.com/verygoodplugins/automem/blob/8e825a9df23701c5cfdf587676b86afe43723c6d/automem/config.py#L276-L399). Each of ten new projects has two service routes, two subsystem notes and two responders. One post changes hands on day 30 and becomes vacant on day 90. Both services are queried at days 1, 7, 30 and 90. Five projects have only the membership links to subsystem notes. The other five also have incidental links to the opposite subsystem. Both use the same generic service-to-responder links. This measures the value of structure **already written**. The experiment does not establish how often AutoMem would have these edges in normal use.

## Matched outcomes

All policies received the same initial result and shared at most one wider search at depth 25. We kept the previous contact and direct-lookup rules. An existing service with multiple visible links can now trigger a wider search when its subsystem does not match. To break a tie, a unique service must have a neighboring note sharing a query word of at least four characters other than the project name. The last two columns differ in which neighboring notes count toward this match. The existing responder check uses RELATES_TO throughout.

| Questions | Previous selector | Any neighboring note | Only PART_OF neighbors |
|---|---:|---:|---:|
| Named subsystem, separate branches | 7/40 | 37/40 | 37/40 |
| Named subsystem, branches also linked to each other’s subsystem | 6/40 | 6/40 | 40/40 |
| Paraphrase, separate branches | 20/40 | 20/40 | 20/40 |
| Paraphrase, branches also linked to each other’s subsystem | 3/40 | 4/40 | 3/40 |

Of the 64 gains, 30 were achievable by matching neighboring text alone. The other 34 required distinguishing link types in this comparison. All ten projects gained on the named questions. The three remaining misses were all for Fir's catalog service on days 7, 30 and 90. Two of the 40 successes in the cross-linked group also contained the competing route. A hit means the context included the route, current contact or vacancy, and subsystem note. The scorer checked the route and contact appeared together. It does not evaluate generated answers or whether an agent would choose correctly with both routes present.

The same word matching failed when “reservations” stood in for “booking.” On another 40 deliberately underspecified questions, the typed policy left the previous result unchanged. These are checks for changes, excluded from accuracy because no single service is specified. The fixture uses five question templates. Repeated checkpoints are correlated.

## Costs and failure modes

- On the 490 new requests the previous selector needed 108 wider searches and the typed selector needed 187. Of those 187, 120 were for paraphrased or underspecified requests with no benefit. The median shared extra lookup took 17.3 ms across 198 actual fetches including the stress test, excluding embedding and network time. The lab suppresses access writes. A second live recall could reinforce unseen memories.
- Reversing the membership and incidental labels on visible subsystem links during selection reduced the cross-linked named group to **2/40**. In the other 38 responses the competing route appeared without complete evidence for the requested service. This deliberately extreme corruption check tests reliance on labels. It does not estimate an error rate in the field.
- Every response retained the first result and stayed within five rows, 100 words including inline content, and its own previous and initial word counts on the same store. Named requests totaled 2,287 words versus 2,564 previously. This comparison holds the supplied graph fixed. Adding links can itself increase the initial payload. Word counts are a proxy for reader context, and omit transport, formatting and metadata.
- All 880 previous questions had identical results under the typed and previous policies, including the five previously difficult projects. All 1,010 direct and historical controls across both corpora kept identical result lists, with 976 hits and no retries. No current response contained a full retired source text. The 64 gains had zero paired losses under correct labels.

**Recommendation.** Stop short of a product change. Before investing in a more flexible matcher, establish whether ordinary writes provide reliable subsystem membership at all. If those links are scarce, the extra searches would buy very little.

## Verification

[Replay and receipt checks](../../experiments/lifecycle90/README.md#competing-services) cover 1,370 questions with cached BAAI/bge-small-en-v1.5 (384 dimensions), real FalkorDB and Qdrant and a fixed clock on [the reviewed AutoMem revision](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d). The selector now charges the word count that fit before replacement, including when a reader skips an oversized segment. Rerunning the four fixtures preserved every paired result. All four VPS jobs passed with cleanup, matched vectors and no embedding fallback. The new store ended with 200 documents and 70 directed edges including 20 membership links. The other jobs matched prior vector digests, daily counts, initial scores and previous selector scores. No production data or paid inference was used.

| Fixture | VPS receipt |
|---|---|
| New paired services | `f12d94c21c78d676` |
| Original development and held-out | `4ff97b5b4e844bbe` |
| Additional wording | `f0f713146f86d105` |
| Previous competing links | `c82d9591d6bc5d49` |
