# What reached the caller after 90 days?

[Reproduction and scoring](../../experiments/lifecycle90/README.md) · [Worker](../../experiments/lifecycle90/pilot.py) · [Synthetic projects](../../experiments/lifecycle90/projects.json) · [Receipt checks](../../experiments/lifecycle90/report.py)

**Keep the product defaults.** In this pilot, supplying a link from a project's gateway to its owner helped more than requesting expansion. The caller could already read the owner in the gateway's inline relations. The benefit depended heavily on how the project and question were worded.

## What reached the caller

The first run used 10 development projects and 10 separate projects with different names and wording. Each project contributed 17 questions at four checkpoints. A complete hit requires every labeled source text within five results and a 100-word budget including inline relations. A vacancy requires the route and the notice that coverage ended. Empty results cannot pass. Stale counts are current requests containing any complete retired source in the uncapped rows, including nested fields. History requests are exempt.

| Retrieval | Development hits | Held-out hits | Held-out owner | Held-out vacancy | Held-out stale | Held-out mean words |
|---|---:|---:|---:|---:|---:|---:|
| Raw cosine | 138/170 | 127/170 | 0/30 | 0/10 | 47/150 | 43.9 |
| Cold AutoMem | 140/170 | 123/170 | 0/30 | 0/10 | 0/150 | 42.6 |
| Semantic links | 140/170 | 123/170 | 0/30 | 0/10 | 0/150 | 96.4 |
| Written links, inline only | 168/170 | 132/170 | 9/30 | 0/10 | 0/150 | 44.2 |
| Written links, expansion on | 166/170 | 127/170 | 4/30 | 0/10 | 0/150 | 44.3 |
| Plus clustering | 166/170 | 127/170 | 4/30 | 0/10 | 0/150 | 44.3 |
| Plus decay before clustering | 166/170 | 127/170 | 4/30 | 0/10 | 0/150 | 44.3 |

On the held-out projects, switching from raw to cold recovered three database decisions and lost seven repair questions. Raw retrieval kept superseded material by design. AutoMem received explicit invalidations. This comparison measures the value of honoring known updates and cannot establish automatic detection. All AutoMem arms found all 20 requested historical originals and all 30 unique shift details per split.

Adding written links without expansion recovered 28 development questions across all ten projects and nine held-out questions across nine projects. It lost none. Requesting expansion then lost two development and five held-out hits with no offsetting wins. On development, inline links covered all 30 owner and all ten vacancy questions. On held-out data the vacancy gain disappeared entirely. The fixture varies both records and questions between splits, so this comparison cannot attribute the gap to a particular phrase.

## Where the owner evidence went

A diagnostic repeat counted the two required sources separately before applying the word budget. For example, the held-out question “Whom do I page for the service behind Atlas?” needs a record connecting Atlas to Dawn and the coverage record for Dawn. The first record mentions neither paging nor an owner.

| Written links, expansion off | Gateway in top five | Complete after inline links | Lost to word budget |
|---|---:|---:|---:|
| Development, owner or vacancy | 40/40 | 40/40 | 0 |
| Held-out, owner | 9/30 | 9/30 | 0 |
| Held-out, vacancy | 0/10 | 0/10 | 0 |

In all 31 held-out misses, neither source was in the top five. When the gateway did appear, the inline evidence always completed the pair. With expansion enabled the gateway appeared in only four held-out requests. Five returned the owner without the route connecting the owner to the project. Removing the word cap recovered no misses.

**Next test.** Check the gateway's rank on fresh project histories with natural questions. Compare the existing five-result request with a wider internal candidate pool while keeping the five-result output and 100-word budget. If the gateway is usually absent even from that pool, investigate query matching before trying additional traversal. The present design cannot separate the effects of wording, competing projects and age.

## Maintenance and link construction

The stock semantic linker produced 319 development pairs and 346 held-out pairs by day 90. Neither set contained any of the 30 intended gateway-to-coverage pairs per split. Of the held-out pairs, 159 spanned projects. Similar wording can legitimately connect projects. These are counts of connections, not precision labels. The product excludes `SIMILAR_TO` from default expansion. The semantic arm returned zero expansion candidates, used more of the word allowance and changed no hit verdicts.

The four simulated decay passes wrote and verified 940 source scores across the two splits. Equally important notes finished at 0.30631 with recent access and 0.18 without it. The durable decision finished at its 0.288 importance floor. Decay changed the number of held-out summaries from nine to seven. No summary appeared as a top-level result and neither maintenance step changed a single hit verdict. The default direct relevance weight is zero. This workload can detect maintenance effects on storage, but cannot establish better answer quality from consolidation or decay.

Every held-out summary combined sources from multiple projects. In the clustering arm, four of nine repeated an existing member set. A further pass over unchanged inputs after scoring added four more duplicate groups. This provides a concrete regression case for [AutoMem PR #360](https://github.com/verygoodplugins/automem/pull/360). The pilot ran against the pinned public commit, without the proposed fix.

## Provenance

The isolated CPU lab ran [AutoMem 8e825a9](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d) with cached FastEmbed BAAI/bge-small-en-v1.5, 384 dimensions. The two-project smoke `ad2a5fbebbc8c7fb` established wiring only. First full job `07482424980e189c` took 95.0 worker seconds. The first worker hash was `48269940a78efcbfd3001d4f6ad0d6643e85f18098173686e4f4d72f8134aff7`.

The diagnostic repeat `78cd14a54396d246` used the initial diagnostic worker and took 93.1 worker seconds. Only post-retrieval counters changed. The worker SHA-256 is `6ce38d30d38e70fd0c6e94b0564ec00c55ec2caf78297ddc89e0b18b7975b2e1`. Both runs used fixture SHA-256 `cb1b225601a4fc7aa5f4b37bec9b5a7a993604ad8a3dcc9f3d255c2f8eae9a6f`. Each made 2,040 AutoMem recall requests and 340 raw comparisons. All AutoMem requests reported vector matches, with zero fallback calls. All hit flags, stale flags, packed word counts, checkpoint metrics and vector digests matched across runs. All three jobs confirmed cleanup. Median held-out in-process cold recall was 8.5–9.2 ms across runs, versus 14.1–15.0 ms with semantic links. These exploratory timings exclude query embedding and network transit.

This is a small synthetic retrieval experiment. The histories share templates and compete inside each split. The same questions recur at checkpoints. No judge, answer generator, private data, paid inference, product default change or nightly schedule change was involved. These are exploratory findings, outside the official AutoMem benchmark series.

The checked-in worker now rejects every individual vector fallback, compares exact retirement times in both stores and checks for retired IDs with visible content in current results. Job `6c00f6207b33dbee` ran this version (SHA-256 `d031787e366e492866fe9c8cee4ca0da0a009fe50ba5857c724744cbfbc1928b`) in 97.3 worker seconds. Every recorded field across both splits and six arms matched the earlier diagnostic except timing.
