# Which useful links survive ordinary writes?

The [competing services experiment](SUMMARY-20261230-paths.md) supplied the correct graph. This follow-up found that **one of its central facts exists only in that graph**. For example, the notes say Opal routes jobs through both Spiral and Lark. Other notes name the booking and payments subsystems. Nothing in the prose says which service handles booking. Swapping the two assignments leaves every input sentence unchanged.

## Three ways to build the graph

The same ten synthetic projects, 200 notes, retirements and 490 probes ran on three fresh VPS stores. All used batch writes and the pinned product's [enrichment routine](https://github.com/verygoodplugins/automem/blob/8e825a9df23701c5cfdf587676b86afe43723c6d/automem/enrichment/runtime_orchestration.py#L391-L501) synchronously once per new note. At each checkpoint the second and third stores also received explicit associations. Each used the [same selector](../../experiments/lifecycle90/paths.py).

| Writer | Correct route → contact or vacancy | Correct PART_OF | All three texts, named subsystem | All three texts, paraphrase | Both links with the route in context |
|---|---:|---:|---:|---:|---:|
| Automatic enrichment | 0/40 | 0/20 | 0/80 | 0/80 | 0/160 |
| Enrichment plus agent-authored links | 40/40 | 0/20 | 4/80 | 14/80 | 0/160 |
| Enrichment plus reference links | 40/40 | 20/20 | 61/80 | 12/80 | 71/160 |

Each answer requires the route, current responder or vacancy, and subsystem note. The last column also requires both directed link types and all three texts retained together on the same route row. The three texts can coincide without proving which service belongs to which subsystem. The agent's 18 text hits illustrate that difference. These scores measure evidence, not generated answers.

**What the writer knew.** The session that authored the [frozen associations](../../experiments/lifecycle90/associations.json) had seen the fixture and answers. It used the shuffled texts and opaque IDs to connect each service route to explicit on-call updates, leaving unsupported membership unspecified. All 40 choices matched the reference, with no extra associations. This is a feasibility demonstration with a deliberate direction convention. It cannot estimate a fresh agent's accuracy or how often one would write these links unprompted. The reference additionally supplies 20 memberships and ten incidental links.

**What enrichment produced.** The automatic graph had 318 distinct symmetric similarity pairs and 300 directed temporal links. Even ignoring types, zero directed pairs joined a route to its responder and one joined a route to the intended subsystem. Cross-project edges accounted for 120 similarity pairs and 270 temporal links. Those links express similarity or timing, so a cross-project link alone is not a false assertion of ownership. All three stores had identical automatic edges at each checkpoint. The [pinned enrichment helpers](https://github.com/verygoodplugins/automem/blob/8e825a9df23701c5cfdf587676b86afe43723c6d/automem/enrichment/runtime_helpers.py) create temporal, pattern and similarity relationships. They do not infer subsystem membership.

## Context and controls

For each question we applied the same ceiling as the automatic store actually used, up to 100 whitespace words across five top-level results and inline text. The worker first selected rows under the usual pilot limits. The reader then repacked them at the matched ceiling. A shortened summary consumed its actual words and earned no full-source credit. With the full 100-word allowance, the three stores retrieved all required texts on 0, 35 and 99 of 160 requests respectively. The matched ceiling reduces the last two to 18 and 73. The reference gained on named lookups and scored two fewer paraphrase hits than the agent arm. These ten projects share templates and repeated checkpoints.

All three stores had the same top-level rankings and hit outcomes across 270 direct queries (261 hits) and 20 historical queries (20 hits). Inline material changed. Each store also saw 40 underspecified requests excluded from accuracy. No current response exposed an exact full retired text. We did not measure tokenized client payload, asynchronous queue timing, or consolidation after enrichment.

## Decision

Keep the retrieval rule experimental. Before changing ranking or prompting agents to add more links, compare a small number of unambiguous histories with the same histories missing the mapping. For example, explicitly state “Opal booking runs through Lark.” A blind writer should preserve that fact and abstain when the mapping is absent. This separates failure to capture a stated relationship from guessing one.

## Verification

[Replay instructions](../../experiments/lifecycle90/README.md#graph-construction) and [receipt checker](../../experiments/lifecycle90/construction_report.py). All three stores used the same [AutoMem revision](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d), graph and vector databases, simulated dates, and cached BAAI/bge-small-en-v1.5 (384 dimensions) with matching vector digests. All 1,470 initial searches had vector matches. The optional spaCy model was unavailable, so entity extraction used the built-in regex fallback. No embedding fallback or paid model calls occurred.

| Job | Status |
|---|---|
| `0400f29bb9f7ef01` | First attempt failed on a shortened inline note. Fixed the scorer before the three measured runs. |
| `73b9863c19362bee` | Automatic, passed |
| `e06cbc8a7e3eb294` | Agent, passed |
| `1cc4590dfd104bbd` | Reference, passed |

All four jobs reported cleanup. The observations concern the VPS configuration and synthetic inputs only.
