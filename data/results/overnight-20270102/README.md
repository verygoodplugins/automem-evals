# Overnight benchmark evidence

Start with the [report](../SUMMARY-20270102-overnight.md). These are exploratory checks of two pinned revisions. This directory follows the [retention policy](../../../.gitignore#L20-L28). It keeps compact comparisons and the audit trail. The per-question trees, raw model output, prompts and full rankings stay local.

## Check the records offline

Run `python3 verify.py` here with Python 3.10 or later. It checks hashes, job IDs, cleanup and paired input digests, the comparison arithmetic, project repeats and the recorded budget. A fresh checkout can verify those records. It cannot regenerate individual responses.

An operator with the original local tables can add `--details /path/to/overnight-20270102`. This checks every file in [LOCAL-SHA256SUMS](LOCAL-SHA256SUMS) before recounting the full-suite pairs, the reader comparisons and selected diagnostic results. The table directory contains no credentials. Keep it outside the repository. Neither command runs a benchmark or makes a network request.

## Read the tables

- [Jobs](jobs.csv) identify each successful worker, input fixture, revision and cleanup outcome. Vector hashes for multi-arm project jobs combine sorted arm digests. [Excluded attempts](excluded.csv) identify the corresponding reruns.
- [Comparisons](comparison.csv) include full-suite results and the breakdown for BEAM 100K. `lc` means LoCoMo, `lm` means LongMemEval-S and `b1`, `b5` and `bm` are BEAM 100K, 500K and 1M. `proxy100` is a sum of proxy scores. Divide by the row count for a mean. See the [audit](audit.csv) for the number of ordered lists that changed at each cutoff and [latency](latency.csv) for in-process timings.
- [Project cycles](cycle.csv), [live checks](checks.csv), [synthetic comparison](synthetic.md) and [tag check](context-case.txt) cover effects outside the conversation benchmarks. In the live checks, edge counts are directed and PATCH status codes are ordered by confidence, importance and content.
- [Usage](usage.csv) separates actual model identifiers, token counts, local request timing and estimated charges in billionths of a dollar. Classification used its own sublimit.

## Repeat the retrieval jobs

The benchmark Mac retains the exact eight worker scripts and 77 sanitized fixtures under `~/.local/state/automem-evals/memops-vps/overnight/detailed/inputs`. This 309 MiB archive is local. A fresh clone alone cannot replay the jobs. Run `python3 verify.py --inputs "$archive"` with that directory to match all 146 receipts before rerunning anything.

The eight confidence controls use `latest/<job>.json`. For paired runs use `queue/<job-without-dev-or-prior-prefix>.json`. The worker in the same folder and the full revision are listed in [jobs.csv](jobs.csv). Review the worker and fixture and follow the lab instructions for submitting an exact public revision. Compare a repeat against the corresponding saved fixture digest. Keep model scoring separate. The archive contains no paid client or model credentials.
