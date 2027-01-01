# MemOps retrieval on the AutoMem VPS

[Decision and limitations](../../data/results/SUMMARY-20270101-memops.md) · [Results and job IDs](results.md) · [Upstream data](https://github.com/MemTensor/MemOps/tree/312af65e2c7b6d1b70f062ffa8b4cde32aaf6f35) · [Adapter design](https://github.com/verygoodplugins/automem-evals/pull/109)

This experiment asks whether turning up `SEARCH_WEIGHT_RELEVANCE` makes it easier to find the conversation turns that MemOps cites. The local scorer compares IDs. It never generates or grades an answer.

## Sample

A02 was the initial pilot. For each of B, C and D we took the first topic in filename order meeting the same checks before scoring. Each topic has five operations, 25 distinct questions within their records, complete mappings from quoted evidence to user turns and 50 conversations per long record. The four long samples contain 5,427 user turns. Short A02 has three conversations per record. These are selected examples from the pinned release.

`prepare.py` checks the hash of the reviewed adapter from #109, verifies all 403 evidence files and reads the injected histories directly from the pinned Git object. It checks the quoted evidence locally. Each fixture contains the user turns and questions with uniform scope tags. The separate key holds the target IDs and rubric labels. Only the two A02 writer controls use annotated changes, reflections and link endpoints.

## How to reproduce

Use Python 3.10+ with assertions enabled in this directory. Keep fixtures and receipts outside the repository. In a fresh checkout, fetch the two pinned sources first.

```bash
work=$(mktemp -d)
up=312af65e2c7b6d1b70f062ffa8b4cde32aaf6f35
git fetch origin agent/hub-developer/73df6aca
git init -q "$work/upstream"
git -C "$work/upstream" fetch --depth 1 https://github.com/MemTensor/MemOps.git "$up"
git -C "$work/upstream" checkout "$up" -- generated_result/2-evidence_conversation

python3 -B -m unittest
python3 -B prepare.py "$work/upstream" "$work/short"
python3 -B prepare.py "$work/upstream" "$work/adj" --sweep
for topic in A02 B01 C10 D05; do
    name="$topic"
    if [ "$topic" = A02 ]; then name=long; fi
    python3 -B prepare.py "$work/upstream" "$work/$name" --topic "$topic" --long --sweep
    python3 -B prepare.py "$work/upstream" "$work/${name}25" --topic "$topic" --long --proposed
done
for arm in state linked; do
    python3 -B prepare.py "$work/upstream" "$work/$arm" --long --sweep --arm "$arm"
done
```

Read the local lab README and check existing jobs first. Review the public core revision, worker and each public fixture before submission. Run one job at a time, starting with `short`. Keep the key on the scoring machine. Save the ID before waiting. If disconnected, check that ID and retrieve its result before considering a retry.

```bash
bench="$HOME/.local/bin/automem-bench"
"$HOME/.local/bin/automem-lab" status
"$bench" list
core=e8e556f56d9bf0df74f6a446cd594076a1027c9e
name=short
"$bench" submit "$core" worker.py --fixture "$work/$name.json" \
    --reviewed-public --seconds 1200 --notify > "$work/$name.submit"
id=$(jq -er .id "$work/$name.submit")
"$bench" watch "$id" > "$work/$name.result"
python3 -B score.py "$work/$name"
```

Use the same submit, watch and score commands with the remaining fixture names from the preparation step. After all 12 results are available, `python3 -B report.py "$work"` reproduces the tables. The worker grew in stages as the pilot passed. Original worker SHA-256 prefixes were `3f200172a30e` for short, adj and long, `7e70857aa3f4` for B01, C10 and D05, `1df6ba61c5ad` for state and linked, and `d637ff0e6972` for the 0.25 runs. The checked-in worker supports all fixtures. After formatting, a separate verification job (`569e2b4e442654d8`, script `f45e58009f7f`) reproduced all 325 short-sweep rankings and scores. The earlier worker omitted the two new zero counters for retired records and edges. This repeat is excluded from the tables.

## What stays fixed

- The VPS runs the real Flask endpoints with isolated FalkorDB and Qdrant. Local FastEmbed uses `BAAI/bge-small-en-v1.5` with 384 dimensions. The worker batches document and query embeddings, rejects unexpected embedding calls and checks the vector count. Timings exclude query embedding and network transit.
- Raw turns have importance 0.6, confidence 0.9 and type `Context`. IDs are deterministic. Each conversation advances the clock one day from January 1, 2026 UTC, and each turn one minute. Reads do not update access times. Ordinary search recency remains enabled.
- All questions use the adapter's current or history mode, exact conversation scope and `limit=10`. Rank one and five are prefixes of those responses. Only top-level source IDs count. Binary nDCG@10 gives earlier cited turns more credit and normalizes against the best ordering for each question.
- Each job starts with an unweighted read before decay. Sweeps execute AutoMem's decay pass at the end of the history and again after 30 days of inactivity. The worker checks all processed records, both stores' scores and unchanged access times. This exercises the decay step alone.
- The initial sweep varies the scoring constant in process. The proposal runs load `SEARCH_WEIGHT_RELEVANCE=0.25` before importing the application, with zero-weight controls on both sides. The worker checks the effective weight on each response. The report verifies control stability, identical inputs and embedding digests across paired jobs and the predicted score change for shared IDs within 0.000001.
- The two writer controls add the same five validity end dates and two reflections. The linked version adds six `DERIVED_FROM` and four `INVALIDATED_BY` edges. The worker checks the stored links and rejects retired content in current results. These controls do not score autonomous writing, permanent erasure or expanded graph traversal.
