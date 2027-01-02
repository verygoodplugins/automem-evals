# Rebuild the confidence-weight inputs

The three archived lab scripts are the exact inputs used for the January 2 [report](../../SUMMARY-20270102-confidence-weight.md). The builder copies [worker.py](worker.py) for LongMemEval-S, applies [loc.patch](loc.patch) to that worker for LoCoMo and applies [life.patch](life.patch) to the [lifecycle pilot](../../../../experiments/lifecycle90/pilot.py). The archived code retains unused helpers from earlier experiments so its hashes remain verifiable.

From the evals repository root at this revision, point the first argument at a core checkout’s `tests/benchmarks` directory containing `locomo/data/locomo10.json` and `longmemeval/data/longmemeval_s_cleaned.json`. Use Python 3.12 and the standard `patch` command. Choose a new output directory outside this repository.

```sh
python3.12 -B data/results/confidence-weight-20270102/replay/build.py \
  ../automem/tests/benchmarks /tmp/automem-confidence-replay
```

This step makes no network calls. It checks both public dataset hashes, reproduces the four historical scanner exclusions before selection, and checks all eight pairs of worker and fixture hashes against [jobs.csv](../jobs.csv). Use only a build that verifies every row. The scanner can change over time. Apply the lab’s current review and input checks again before submitting any job.

For a new VPS run, use core `ff5414d0f7edeb53d0d569e5b866b61940f9ca3e` and the script printed for each job with the corresponding `<name>.json` fixture. Keep the `.key` files local. They map each query to its scope, ID, category and zero-based evidence indices in order. The public dataset worker returns two lists of ranks and timings per query, default then zero. A null zero-weight list in a LoCoMo control means the worker verified exact equality to that question’s offline zero-weight list.

For the public datasets, compare the first returned index and the first five and ten indices with the key. For lifecycle, each paired row includes day, project, question kind, then default and zero results. Each result contains first hit, complete evidence, stale exposure, words used and milliseconds. Aggregate separately by condition. First-hit wins and losses count questions that change from miss to hit or hit to miss. Timing and rankings can vary on a new stack even with identical inputs.
