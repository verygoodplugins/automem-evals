# Does confidence help when the classifier actually uses Luna?

**Keep the current ranking default for now.** Turning off confidence brought 15 more cited turns into the first five results across 160 MemOps follow-ups. It also replaced five correct first results and recovered three. Preserving only the confidence supplied by the caller brought useful summaries into view, some at the expense of the source passages the benchmark counts.

## What reached the reader

Each question cites one or more original conversation turns. A first hit means the first result was one of those turns. Sources counts distinct cited turns delivered per question within the first five results, summed across questions. The 160 questions cite 500 turns in total. Any and all count questions. Timings are median in-process recall times in milliseconds with precomputed query vectors.

| Policy | First | Sources in five | Any in five | Any in ten | All in ten | ms |
|---|---:|---:|---:|---:|---:|---:|
| Current, 0.05 for all | 71 | 209 | 136 | 154 | 55 | 55.0 |
| Zero for all | 69 | 224 | 139 | 154 | 58 | 55.0 |
| 0.05 for caller-supplied confidence only | 69 | 221 | 138 | 154 | 58 | 54.6 |

At zero weight, 21 questions gained cited turns in five results and six lost some. Seven gained complete coverage in ten and four lost it. The first-result tradeoff depended on the histories. The original 80 questions fell from 39 to 35 first hits, while the separate 80 [holdout questions](SUMMARY-20270101-luna-holdout.md) improved from 32 to 34. Both groups gained sources in five, from 110 to 116 and from 99 to 108 respectively. Both current and zero reproduced the prior holdout rankings for all 100 queries including the 20 setup probes.

## Why the third policy needs a different check

Only eight of the 40 histories contained confidence supplied by a caller. The benchmark supplies a reflection summarizing the user's preferences at 0.9 in each of these histories. One also has a speculative alternative at 0.3. The other 128 scored questions had identical scores and rankings under zero and caller-only scoring, as expected.

The following breakdown is an exploratory check on the 32 reflection questions. It counts the high-confidence summary and any cited source in the same five results. The speculative reflection never made the first ten. The benchmark assigns credit only for the original turns, so a helpful summary can lower its score.

| Policy | Both summary and source | Source alone | Summary alone | Neither |
|---|---:|---:|---:|---:|
| Current | 1 | 22 | 1 | 8 |
| Zero | 1 | 22 | 2 | 7 |
| Caller only | 7 | 15 | 7 | 3 |

Caller-only scoring changed the first ten results for 22 of these questions compared with zero. It brought the summary into the first five for 14 questions, up from three. Three questions each lost one cited source, including one that lost its only cited source in five. The higher placement of summaries follows directly from the scoring formula. A 0.9 caller score can add 0.045 while automatically classified turns receive no confidence bonus. Even an explicit 0.3 can add 0.015.

For example, B04’s TargetBinding question asks which communication preferences the conversation supports and how far to generalize them. Under caller-only scoring the reflection moved into second place. It directly covers all three positive rubric points, including a preference for short, direct messages. One of two cited turns was displaced. In A02, a summary about structure and autonomy displaced the only cited source in five on a question that asks for supporting examples. The summary describes the preference but omits those examples. Presence of a summary alone cannot establish answer quality.

If the choice between these policies warrants more work, compare answers for the 32 reflection questions at a fixed context budget, blind to the policy. Check the original rubric for correct conclusions, cited support and overgeneralization. This sample has very little low-confidence data and says little about how a human's deliberately tentative notes should rank.

## How to verify

- Eight isolated VPS jobs ran [core after #384](https://github.com/verygoodplugins/automem/commit/ff5414d0f7edeb53d0d569e5b866b61940f9ca3e) with BGE-small-en-v1.5, 384 dimensions, FalkorDB and Qdrant. All passed cleanup. The 40 public histories span 50 simulated days each. We retained validity updates and the nine caller-supplied reflections, omitted links, disabled access writes and kept the ten-result limit. We excluded one OperationTrace setup query per history from scoring.
- The [worker](luna-confidence-20270102/memops.py) ran the real rule pass and replayed the normalized types and scores from cached provider responses after checking the classifier prompt, model, text prefix and generation settings. Of 10,834 memories, 2,208 matched rules and 8,617 used actual `gpt-6-luna` predictions. I verified the original request hashes and model IDs locally. Four noncanonical predictions followed AutoMem's fallback to Context at 0.5. No embedding fallback, new API charge or paid judge was involved.
- The lab recorded the IDs of writes that actually supplied `confidence`. During caller-only scoring it zeroed the confidence input for other candidates on a copy, leaving stored fields unchanged. The three calls shared a clock, query vector and store. Their order rotated through all six permutations. The worker checked repeat rankings, source state and confidence readback. This is a lab intervention. A stored score by itself cannot tell production code who supplied it.
- [Question outcomes](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-confidence-20270102/questions.csv) and [job receipts and hashes](luna-confidence-20270102/jobs.csv) cover the eight jobs. A caller rank of zero means no such memory appeared within ten. The frozen inputs come from the [original replay](../../experiments/memops/replay) and [holdout classification table](https://github.com/verygoodplugins/automem-evals/blob/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results/luna-holdout-20270101/classes.csv).
- The [archive loader](luna-confidence-20270102/archive.py) checks the original tables against pinned digests. See [retention and shallow checkout setup](README.md#historic-comparisons).
- Follow the [MemOps setup](../../experiments/memops/README.md#one-time-setup). From this checkout run `python3.12 -B data/results/luna-confidence-20270102/rebuild.py /path/to/upstream /path/to/new-directory`. It checks all script and input hashes. Keep `*.key` files local. To audit the recorded runs, save the lab's original `result` JSON for each job alongside the generated files as `<topic>mixed.result`, then run `python3.12 -B data/results/luna-confidence-20270102/recount.py /path/to/new-directory`. It checks the original job IDs and exact rows including timings. Fresh runs have new IDs and timings.
