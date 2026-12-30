# Does an older project memory give better evidence?

This pilot compares the same 20 fictional projects over 90 simulated days. It asks whether a caller receives every source needed to answer a question, including when a previously valid answer no longer holds. See the [experiment report](../../data/results/SUMMARY-20261230-lifecycle90.md) for measurements and limitations. This is an exploratory retrieval diagnostic.

## Workload

[Projects](projects.json) supplies ten development histories and ten held-out histories with different names, domains and wording. Each split shares one store per arm so other projects can compete. The splits share the event structure. The development smoke uses the first two projects only. No holdout queries go to a development store. Each history has 15 source records and 17 questions.

| Day | Newly available evidence | Questions per project |
|---|---|---:|
| 1 | Database decision, gateway dependency, owner, temporary repair and an access-control pair | 3 |
| 7 | Six similar shift reports including one unique detail | 4 |
| 30 | New owner and permanent fix. The writer explicitly retires the old owner and temporary fix. | 5 |
| 90 | Owner leaves without a replacement. The writer retires the second owner. | 5 |

The access-control pair consists of two equally important notes. The harness refreshes the access timestamp of one at each checkpoint after creation. Recall probes disable access writes and the harness checks source state before and after each block. It uses the [historical clock approach](../local_pilot/clock/README.md) with checkpoint timestamps, UTC reads in the pinned product modules and a temporary clock around each Flask call. No scheduler runs. Scores use stock formulas at four checkpoints, so no daily scheduling or intervening activity is implied.

## Comparisons

| Arm | Behavior |
|---|---|
| raw | Exact cosine over all original text available by this day, including superseded values, using the same BGE vectors |
| cold | AutoMem with explicit validity updates, no links and no expansion |
| native | Cold plus the product's semantic linker on new sources and the default expansion request |
| inline | Cold with explicit gateway-to-coverage links and expansion disabled |
| written | Same explicit links with expansion requested |
| cluster | Written plus stock clustering at days 7, 30 and 90 |
| decay | Written plus stock decay at every checkpoint before the same clustering schedule |

The cluster and decay arms verify storage effects. Summary creation alone does not establish that a caller can retrieve a summary.

The semantic linker writes `SIMILAR_TO`, which is outside the default set of traversed relation types on this revision. Inline payloads can still contain neighbors. The native arm tests this configuration as shipped, with only the semantic linking step of enrichment. It does not evaluate arbitrary graph traversal. Written links are supplied by the fixture when a fact becomes available. The dependency links count includes historical links. Cross-project pairs measure connectivity, not whether an edge is wrong.

The worker starts a fresh process, graph and collection for each AutoMem arm. It uses in-process Flask requests, real FalkorDB and Qdrant, and cached BGE-small (384 dimensions). No hosted model, generated answer or LLM judge runs. Source IDs are deterministic to stabilize ties. Batch writes initially omit relevance, so the harness initializes it to 1 in both stores for every arm to exercise cluster eligibility. Validity changes use PATCH with readback from both stores. No purge or automatic forgetting runs. Relevance has zero direct ranking weight. The final clustering repeat happens after all scored reads and tests for new summaries with identical member sets.

## Scoring and safeguards

This pilot assumes a populated untagged store with several active records per project. It rejects empty responses as an invalid trial. It does not evaluate abstention or empty collections. The cluster diagnostic compares the member sets actually linked in storage. It checks summary counts and a minimum of five members, but cannot detect every missing edge from a larger group. It does not verify each summary's declared cluster size.

- Five top-level results and up to 100 whitespace words. Read each top-level text followed by its inline relations in response order. Skip whole segments that do not fit. Repeats consume the budget. This is a fixed packing proxy, not the MCP client's tokenizer.
- A hit requires the full text of every labeled source. A link ID, paraphrase or a summary that omits the original text earns no credit. For the vacancy the caller must receive both the route and the withdrawal. An empty response cannot pass. History requires the original owner.
- Separately scan every returned row including nested fields before packing for any exact retired source text on current requests. This can miss fragments and paraphrases. The text scan uses serialized JSON and the fixture test rules out source characters requiring escaping. Stale and complete evidence can coexist.
- The four negative controls mutate audit inputs independently. They check a missing directed edge, duplicate cluster members across summaries, relevance below the importance floor, and an invalidated ID still current. These test the detector. They do not inject faults into a live server.
- The worker checks source counts, stored vectors, validity flags, score parity, actual model, unexpected fallback calls, matched vector searches, mechanism activation and cross-arm vector equality. Request times exclude query embedding and network transit. Per-project paired changes are descriptive because the histories share wording and retrieval pools.

## Run

Use Python 3.12 for the offline checks. The score reader needs the exact script and fixture that produced the receipt.

```sh
python3.12 -B -m unittest discover -s experiments/lifecycle90 -p 'test_*.py'
```

For the Mac CPU lab client, review the [public server revision](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d), [worker](pilot.py) and synthetic fixture before submitting. Read the local lab runbook and check for existing jobs first. Keep clear of the 03:00–03:20 UTC nightly window.

```sh
cd experiments/lifecycle90
~/.local/bin/automem-lab status
~/.local/bin/automem-bench list
~/.local/bin/automem-bench submit 8e825a9df23701c5cfdf587676b86afe43723c6d pilot.py \
    --fixture projects.json --reviewed-public --seconds 1200 --notify
# Set JOB to the returned ID. The watcher writes the receipt locally.
~/.local/bin/automem-bench watch "$JOB"
python3.12 -B report.py "$HOME/.local/share/automem-bench/receipts/$JOB.json"
```

Check the receipt's cleanup flag and logs before interpreting results. Never commit raw worker output. No credentials, private histories or unreviewed checkouts belong on the lab host.

## Gateway follow-up

The [rank study and results](../../data/results/SUMMARY-20261230-gateway.md) follow the 31 misses in the inline arm. [The experimental selector](gateway.py) can see only the query, state mode, original rows and candidates. The [observer](gateway_trial.py) scores both packets after selection. No product files or defaults are changed.

The lab accepts one Python file, so [bundle.py](bundle.py) checks the original pilot digest and inserts an observer into a copy. The trace collects ranks before and after reranking. All three selection trials run the same policy with the same 100-word packer and limit of five. Run from this directory. The checked-in files reproduce the final trials. The initial prototype and pre-veto versions are historical diagnostics.

```sh
out=$(mktemp -d)
python3.12 -B bundle.py gateway_trace.py > "$out/trace.py"
python3.12 -B bundle.py gateway_trial.py > "$out/original.py"
python3.12 -B bundle.py gateway_trial.py --challenge > "$out/challenge.py"
python3.12 -B bundle.py gateway_trial.py --blind > "$out/blind.py"
```

Use the reviewed submission procedure above, one job at a time. Pair the first two scripts with `projects.json`, the third with `challenge.json` and the fourth with `blind.json`. Both supplemental fixtures use the single development store slot in separate jobs. The term “blind” refers to the first evaluation of the shared-name policy on that fixture. The final direct phrase veto was developed after inspecting that evaluation.

The report needs the original pilot receipt `6c00f6207b33dbee` and the four watched receipts in the same folder. It checks hashes, cleanup, exact question order, baseline hit and vector agreement, counts and per-request word ceilings. It prints evidence changes, retries and response changes separately.

```sh
python3.12 -B gateway_report.py "$HOME/.local/share/automem-bench/receipts" \
    "$TRACE_JOB" "$ORIGINAL_JOB" "$CHALLENGE_JOB" "$BLIND_JOB"
```

## Competing services

The [results](../../data/results/SUMMARY-20261230-paths.md) compare the previous selector, matching any adjacent text, and matching only membership links. [path_cases.py](path_cases.py) creates paired questions and synthetic directed edges for [ten projects](paths.json). The [selector](paths.py) receives only the query, state, original and previous packets, visible candidates and matching mode. The [observer](path_trial.py) also checks deliberately swapped edge types on copies of the responses. No extra edges are written during the stress test.

From this directory, build the reviewed lab inputs and run the offline suite.

```sh
out=$(mktemp -d)
for fixture in paths projects challenge blind; do
    python3.12 -B path_bundle.py "$fixture" > "$out/$fixture.py"
done
python3.12 -B -m unittest discover -s . -p 'test_*.py'
```

Follow the public lab submission and watch procedure above, pairing each script with the same basename JSON file, one at a time. The three previous fixture replays also need the previous selector receipts listed in [path_report.py](path_report.py). Use the four new watched job IDs in order.

```sh
python3.12 -B path_report.py "$HOME/.local/share/automem-bench/receipts" \
    "$PATHS_JOB" "$PROJECTS_JOB" "$CHALLENGE_JOB" "$BLIND_JOB"
```

Unchanged server responses use the standard segment packer. Replacement rows must also fit in full before scoring. The report verifies worker and input hashes, model, query counts, cleanup, initial scores, per-question budgets, control stability and the prior replay. The competitor columns track the other service's route only on the new named and paraphrased questions. The ambiguous group has no gold answer and is excluded from accuracy.

## Graph construction

The [writer comparison](../../data/results/SUMMARY-20261230-construction.md) keeps enrichment enabled for every store. From this directory use the following commands to inspect the writer inputs and assemble the single-file workers.

```sh
out=$(mktemp -d)
python3.12 -B writing_notes.py > "$out/notes.jsonl"
for writer in automatic agent reference; do
    python3.12 -B construction.py "$writer" > "$out/$writer.py"
done
```

The [writer input](writing_notes.py) replaces fixture keys with opaque IDs and orders each day's new records by those IDs. The instruction for this session was to link a route to the current on-call information for the named service, add subsystem membership only when supported, and avoid guessing. The writer had seen the answers. The [association replay](associations.json) records source ID, target ID and relation type by day. Only the agent worker includes these choices. The reference worker additionally knows the fixture's subsystem assignments through the supplied edges.

Review the bundles and submit them separately with the same `paths.json` using the lab procedure above. Watch each job through cleanup. The checker verifies the edge sets and reconstructs each output from document positions. After the main document position, each inline segment records its position and relation code. R means RELATES_TO, P means PART_OF and S groups other links. A negative position records the word cost of a shortened segment that earns no source credit. Only the matching R and P links on the route row count toward a complete path. The `hits` column uses the automatic store's allowance per probe and `full` uses the common 100-word ceiling.

```sh
python3.12 -B construction_report.py "$HOME/.local/share/automem-bench/receipts" \
    "$AUTO_JOB" "$AGENT_JOB" "$REFERENCE_JOB"
```
