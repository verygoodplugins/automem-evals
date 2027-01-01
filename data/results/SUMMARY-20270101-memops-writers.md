# Do agent-written links help MemOps retrieval?

**Keep the global relevance weight at zero.** A separate bonus for connected memories helped when a writer chose useful endpoints. The strongest trial put at least one source into the first five results for four additional questions, without displacing any correct first results. None of the graphs rescued the six questions that had no evidence in ten results. Fixing those misses deserves priority over generating more links.

## What reached the reader

The same 80 follow-ups cite 259 turns. Each query retrieves ten results once per condition. We count a cited turn once for each question that uses it. The first result and first five come from that same list. Better and worse count questions whose first five gained or lost evidence compared with the zero-weight control.

| Source of connections | Links | First result cited | Cited in five | Better / worse | All sources in ten | Cited in five after 30 days |
|---|---:|---:|---:|---:|---:|---:|
| Bonus off | — | 36 | 104 | — | 26 | 104 |
| Luna | 306 | 35 | 110 | 6 / 0 | 29 | 108 |
| Sol | 939 | 38 | 121 | 17 / 1 | 33 | 117 |
| Luna, strong across conversations | 76 | 35 | 105 | 4 / 3 | 29 | 105 |
| Sol, strong across conversations | 271 | 37 | 112 | 10 / 3 | 32 | 108 |
| Sol, endpoints rotated within each day | 939 | 34 | 109 | 8 / 3 | 24 | 108 |

With Sol, coverage rose from 40.2% to 46.7% of the 259 citations in five results. The net gains by topic were +5, +3, +3 and +6. Eleven of the 17 extra citations came from current-state questions, six from historical ones. Ten histories gained evidence overall and ten tied. Two first results became correct, and one question lost a second source from the first five. At day 30, 11 questions still gained evidence in five and none lost any. There was no net change in first hits at day 30.

Sol's strongest cross-conversation pairs retained eight of the 17 extra citations with 29% of the edges. This filter also cost two questions their only first-five evidence. Luna's full set produced a smaller gain and displaced one correct first result. Different interfaces and output budgets limit what we can conclude about the models themselves.

The shuffled control kept the Sol graph shape and the dates at both ends of each edge. It moved the endpoints within their original conversations. Some nearby turns are still relevant and 27 directed pairs survived. The control added five citations but lost two first hits overall. [Decay counts adjacent edges](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L204-L224) and [applies a logarithmic bonus](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L250-L269). A mislabeled or reversed edge can earn exactly the same credit. These gains support testing endpoint selection. They do not establish that the written labels or directions are trustworthy.

## Why some lookups missed

The classified corpus exposed a second ranking signal. In “where I should go for the meeting”, [language detection](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/api/recall.py#L1105-L1142) treats “go” as a reference to the programming language. That [activates the style profile](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/api/recall.py#L1165-L1205), which [adds 0.25](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/utils/scoring.py#L120-L123) to each Preference or Style result. This happens even with `SEARCH_WEIGHT_RELEVANCE=0`. A type match alone can outweigh the topical signal.

VPS diagnostic `e1ea6ea72444ee13` replayed all 25 follow-ups in the six histories where any follow-up triggered that profile. It used the same stored predictions, validity dates and 1,631 texts, no graph, no decay and the same ten-result limit. The stock ranks and scores reproduced the four main runs. For **every one of the 13 triggered questions**, Preference or Style memories took all ten slots. Twelve untriggered controls stayed identical.

| Diagnostic on 13 triggered questions | First hit | Cited in five (of 48) | Any in ten |
|---|---:|---:|---:|
| Stock ranking | 0 | 7 | 8 |
| Ignore inferred Go language only | 1 | 9 | 10 |
| Zero the automatic type weight | 3 | 13 | 13 |

Ignoring only the inferred Go language recovered evidence for both queries where the verb was the sole trigger. The second was about a budget. A separate pass zeroed the type weight for all automatic profiles and recovered five of the six original misses. Three triggered questions then lost their only cited turn in the first five while retaining it within ten. A closing stock pass reproduced the opening ranks and scores. The diagnostic ran in 79.1 seconds and cleaned up.

This is a post-hoc check, with no genuine programming-language requests in the affected examples. Start with a regression test that pairs “where should I go” with an explicit Go coding-style lookup. Then test a smaller or evidence-dependent type bonus against both search intents. Keep explicit type requests intact.

## Which links deserve to exist?

An agent correctly linked a colleague's departure to their earlier employment. It also labeled a request for bohemian décor tips and a later dislike of that style as `CONTRADICTS`. The question never asserted a preference. A separate risk in the existing Creative Task is that two low-similarity decisions can [be marked as contrasting](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L403-L424) and [stored as contradictions](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/consolidation.py#L872-L888).

Keep classification per memory. In a separate experiment, give the Creative Task small candidate sets, require support in both texts for the direction and label, and allow abstention. Test `REINFORCES` and `DERIVED_FROM` on explicit evidence alongside counterexamples such as unrelated decisions or questions. Check false contradictions, direct lookups and evidence retrieval against a matched shuffled graph before enabling writes.

## What the experiment isolates

The [earlier annotated experiment](SUMMARY-20270101-memops.md) moved from 119 to 136 cited turns in five results. Here the control starts at 104. This run uses the current [core pin](https://github.com/verygoodplugins/automem/tree/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb), real type predictions and confidence values, and removes all annotated links including replacement edges. The vector digests match the earlier runs. Compare each treatment with its own control. The difference between control scores cannot be attributed to Luna alone.

- The four topics contain 20 histories spanning 50 conversations each, 5,427 public user turns and five fixed reflection texts. All copies keep the 20 validity changes. Writers saw only each complete chronological history with numbered texts. They never saw the evaluation questions, gold evidence IDs, role annotations or existing edges. This tests retrospective writing. It leaves incremental writing and answer quality open.
- `gpt-6-luna` wrote 312 proposed links and abstained on six histories. The request asked for at most 24 links, and one response contained 25. We kept 306 valid, unique pairs. `gpt-6.2-sol` wrote 939 valid pairs in separate Codex sessions. The filters require valid distinct endpoints, a supported type and a single pair per writer and history regardless of direction.
- The [worker](../../experiments/memops/worker.py) recreated each graph through `/associate`, verified all endpoints and types, and ran the real decay pass. For each memory it subtracted the score that memory would have received without links. The ranker added 0.25 times that difference, leaving search recency intact. Reads were observation only. The first question per history was held out of scoring for parity with [the earlier study](https://github.com/verygoodplugins/automem-evals/pull/134).
- Every zero-weight repeat reproduced scores and ranks. At a given age the controls also agreed across all graphs. The offline scorer checked score arithmetic on shared IDs, graph counts, keys, receipts and cleanup. All runs used local `BAAI/bge-small-en-v1.5` and zero unexpected embedding calls. The four main jobs made 3,100 recall requests including repeats, 100 distinct questions and 80 scored follow-ups.
- Latency is descriptive. Across four topics the median of the Sol pass medians was 60.4 ms with the bonus off and 61.3 ms on at day zero. Order was fixed. These times exclude query embedding, network transit and all writing. We cannot infer a product latency change from this sample.

| Topic | VPS job | Stored | Luna classifications | Worker seconds |
|---|---|---:|---:|---:|
| A02 | `a30a93d40a1422eb` | 1,330 | 1,076 | 153.7 |
| B01 | `eb138ef6cddd9ea2` | 1,354 | 1,060 | 161.9 |
| C10 | `d50922efdd1030b7` | 1,354 | 1,078 | 162.1 |
| D05 | `f5939b799c025ab6` | 1,394 | 1,098 | 168.3 |

The four public fixtures are bound to their source and output hashes in [the replay snapshots](../../experiments/memops/replay). The worker SHA-256 begins with `d64d57007f5e`. Run the [writers profile](../../experiments/memops/README.md#replay-the-agent-written-associations) to reproduce the main comparison. The one-off diagnostic used a different worker (`bb60fb072e8b`) on the same core revision. It replayed the four follow-up groups numbered 1 in each topic plus group 2 in A02 and group 3 in B01, using zero-based group numbers. It changed only the inferred language or the context profile's type weight, in separate passes. It is excluded from the profile.

## Provider use and repeat cost

Core rules handled 1,115 turns. The client called [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) once per remaining turn and once per history for link writing. Every API response reported the expected model on the standard tier with zero reasoning tokens. Three unexpected labels (`Opinion`, `Belief` and `Question`) became `Context` at confidence 0.5 under [the core fallback](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/automem/classification/memory_classifier.py#L200-L212). No call was repeated. Only normalized results reached the isolated VPS. The [writers profile](../../experiments/memops/README.md#replay-the-agent-written-associations) verifies the effective classifier and replays these predictions for zero additional API cost.

| Operation | Calls | Input tokens | Cache writes included in input | Output tokens | Estimated USD |
|---|---:|---:|---:|---:|---:|
| Luna classification | 4,312 | 781,684 | 0 | 73,305 | $0.11482 |
| Luna associations | 20 | 198,908 | 198,848 | 5,931 | $0.02783 |
| Total | 4,332 | 980,592 | 198,848 | 79,236 | $0.14265 |

These are usage estimates at standard rates of $0.10 per million ordinary input tokens, $0.125 per million cache writes and $0.50 per million output tokens. The conservative guard charged all input at the write rate, booking $0.162192. Sol used a separate Codex account allowance. No paid answers or judges ran.

For planning, a question plus the ten retrieved texts averaged 710 tokens over 573 distinct question and ordered-ID combinations. The [LongMemEval answer model](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/tests/benchmarks/longmemeval/configs.py#L49) and [canonical judge](https://github.com/verygoodplugins/automem/blob/afb717fbd43b7c55b13f9d0c10b14d0c0b314fcb/tests/benchmarks/judge_policy.py#L9-L11) provide a reference price. Assume [GPT-5 mini](https://developers.openai.com/api/docs/models/gpt-5-mini) uses 800 input and 150 billed output tokens to answer and [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) uses 1,000 input and 100 output to judge. That is about $0.17 per 100 answers with grading. A larger allowance of 2,000 input and 500 output per call including reasoning gives $0.525 per 100. Actual prompts, retry behavior and answer lengths will determine cost.

For 80 questions across two conditions, allow $0.27–$0.84 to answer and judge. Across six conditions at two ages, 960 evaluations would cost $1.63–$5.04. Reusing identical ranked text inputs would reduce that to $0.97–$3.01 for 573 distinct packets if the prompt, time context, model and rubric also match. Add the Luna preparation cost once for a fresh corpus. Replaying a frozen corpus has no preparation charge.
