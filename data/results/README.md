# What belongs in Git?

Keep the conclusion, the evidence needed to judge it and the means to repeat the test. A reviewer should be able to understand the tradeoff from the report alone.

| Commit | Keep local |
|---|---|
| A curated `SUMMARY-*.md`, the dashboard entry and the decision | Per-question rankings, verdicts and model responses |
| Compact totals by suite, category or scope, including paired gains and losses | Per-turn predictions, relationship candidates, quoted spans and graph exports |
| Run metadata such as revisions, model, job IDs, timing, cleanup, costs and hashes | Generated fixtures, prompts, answer keys, raw logs and private data |
| The runner, replay instructions and narrowly scoped, reviewed test inputs | Copies of a generated run in another file format |

Use a directory outside the checkout for run files. Link reports and dashboard entries to tracked evidence. To support an optional local recount, record checksums and explain what can be verified without the local files. A published row count or a digest alone cannot reproduce a run.

The [ignore rules](../../.gitignore) exclude generated result tables at every depth. For a useful aggregate or an essential frozen input, document its purpose and add a specific path exception in the same review. Inspect the contents, including sample text and sensitive fields. A filename such as `jobs.csv` alone does not grant an exception. The offline suite checks the Git index, including forced additions. Run `python3 -m unittest discover -s scripts -p 'test_result_retention.py'` before submitting.

## Historic comparisons

[The snapshot after #138](https://github.com/verygoodplugins/automem-evals/tree/2116820a7980da35c15c44fadeb9dcac7a1f459c/data/results) preserves the ten detailed tables from #136–138. The Luna confidence replay reads two of those tables by commit and digest. A full checkout includes them in history. Shallow checkouts can fetch that commit once with `git fetch origin 2116820a7980da35c15c44fadeb9dcac7a1f459c`. In a partial clone, prefetch both blobs by running the commands below while online. The archive loader disables network access.

```bash
snapshot=2116820a7980da35c15c44fadeb9dcac7a1f459c
git show "$snapshot:data/results/luna-holdout-20270101/classes.csv" > /dev/null
git show "$snapshot:data/results/luna-confidence-20270102/questions.csv" > /dev/null
```

Future runs should keep generated rows outside Git from the outset.
