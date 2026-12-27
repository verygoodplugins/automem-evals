# Synthetic lifecycle diagnostics

[Local pilot](../local_pilot/README.md) · [Kickoff prompt](../local_pilot/KICKOFF.md) · [Source checks](checks/) · [Recorded results](results/)

These local controls exercise the API, consolidation jobs, graph, vector search and MCP formatter on synthetic records. They use local embeddings and no LLM judge. The results are exploratory. Use independent private replays before choosing a policy.

## Which records should remain current?

Five fictional projects each have five briefings, one durable outcome and one detail found only in the briefings. [Each policy](checks/split.py) gets the same three questions per project. Success means retrieving the required evidence in the first five results. A history lookup must recover the original briefing.

| Policy | Outcome at rank one | Outcome in top five | Unique detail in top five | Source in history | Old briefings in outcome results |
|---|---:|---:|---:|---:|---:|
| Unchanged | 3/5 | 3/5 | 5/5 | 5/5 | 22/25 |
| Give relevance weight 0.20 | 3/5 | 3/5 | 5/5 | 5/5 | 22/25 |
| Expire next day | 5/5 | 5/5 | 0/5 | 5/5 | 0/12 |
| Save the detail separately | 3/5 | 3/5 | 5/5 | 5/5 | 17/25 |
| Save the detail and expire next day | 3/5 | 5/5 | 5/5 | 5/5 | 0/15 |

[Recorded ranks](results/retention.json) show the tradeoff. The combined policy kept every required item within five slots. Two outcomes ranked behind another fact. Handwritten extracted facts are an upper bound on extraction quality. The experiment uses `t_invalid` and `state_mode=history` and retains original sources. The final column counts actual rows returned.

## What else to check

* [Decay](results/decay_0.json) changed stored relevance while the query scores stayed constant with zero relevance weight. Compare [weight 0.20](results/decay_0.2.json). The clock patch advances maintenance jobs only. Relative-date parsing, access timestamps and recall still require separate controls for a historical replay.
* [Expiry](results/expiry.json) and [no expiry](results/no_expiry.json) cover enrichment, clustering and associations. Inspect which old records remain eligible for jobs. [Repeated clustering](results/cluster.json) added two summary nodes without removing the originals from the five results.
* [Geometry](results/geometry.json) tests 78 synthetic seed records. The native linker found one pair with the snapshot vectors and 20 with local BGE at the same setting. This measures density. To assess quality, label the edges and [calibrate the thresholds](results/calibration.json) separately. Some proposed edges cross project tags.
* [Payload](results/payload.json) counts serialized bytes in multiple formats. The shared neighbor occurred once in formatted text and three times in the API JSON in the [diamond case](results/diamond.json). Measure the channel the client actually sends and apply its tokenizer.

## Reproduce locally

From the evals checkout use Python 3.12, Git, Docker Compose v2, curl, Node 24, npm and sibling clones of `automem` and `mcp-automem`. The [preparation script](../local_pilot/prepare_lab.sh) exports pinned sources, including only the clock changes from the AutoMem patch. It requires a fresh destination outside any Git repository. The Python and npm packages, public BGE-small revision and pinned containers require internet access on first use.

```sh
bash experiments/local_pilot/prepare_lab.sh lifecycle "$HOME/automem-lifecycle-lab"
cd "$HOME/automem-lifecycle-lab"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r base/automem-evals/experiments/controlled/requirements.txt
npm ci --ignore-scripts --prefix base/mcp-automem
python base/automem-evals/experiments/controlled/cache_model.py "$PWD/models"
bash run.sh
```

Use a local Docker daemon and free loopback ports 16387 and 16338. Do not run both lab modes concurrently. The launcher creates a random Compose project, starts two services, checks readiness, runs the checks, verifies stable findings and removes its own temporary project and volumes on exit. The app runs with a fresh graph and collection for each arm. The launcher disables the periodic scheduler and explicitly invokes specific jobs. The size limit is raised to accommodate historical-style fixtures.

Generated files under the exported `checks/` directory include synthetic API responses. Keep them out of source control. The bundled results omit raw response bodies. Timestamps, response sizes and selected cluster examples can vary. Compare the stable checks in [verify.py](verify.py) before drawing conclusions.
