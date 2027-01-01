# Operating the synthetic CPU lab

[Acceptance results](RESULTS.md) · [Host setup](HOST.md) · [Nightly operation](#nightly-operation) · [Original handoff](../INFRASTRUCTURE.md)

A dedicated VM accepts one pinned synthetic job over SSH. Normal use needs no cloud or GitHub credentials. A local timer reserves the same slot at 03:00 UTC. There is no public queue, GitHub runner or model server. The operator needs the verified SSH alias.

## Dispatch from the operator Mac

Ask the evaluation lead for the CPU slot before measuring latency. Avoid the 03:00–03:20 UTC window. Use this shell function in a trusted terminal. Only the five listed commands can be passed to the dispatcher.

```sh
lab_cpu() {
    [ "$#" -eq 1 ] || return 64
    case "$1" in
        status|compare|timing|capacity|report) ;;
        *) return 64 ;;
    esac
    ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no \
        -o ClearAllForwardings=yes automem-lab \
        "sudo -n -H -u lab-cpu /usr/local/bin/automem-lab $1"
}

lab_cpu status
```

| Command | Expected result |
|---|---|
| `lab_cpu status` | Read the unit state, object counts, free bytes, most recent attempt and nightly receipt. Start only when inactive with all three counts zero. |
| `lab_cpu compare` | Check all four fixed-clock passes on the same 2,500 records. |
| `lab_cpu timing` | Run two stock passes per size at 500, 2,500 and 5,000. |
| `lab_cpu capacity` | Bring up three distinct graph/vector pairs and seed 5,000 records in each. Check isolation and remove all three projects. |
| `lab_cpu report` | Return the most recent attempt's completed aggregate JSON. Save before starting another job. |

A launch reply means systemd accepted a job. It survives an SSH disconnect and has a 20-minute deadline. Concurrent launches fail. Wait for `inactive` and an empty inventory, then check the new attempt and the matching report. For example, with the CPU slot reserved, this Bash script runs all three operations in sequence. It needs Python 3.12 locally and the function above.

```bash
set -euo pipefail
umask 077
out=$(mktemp -d "$HOME/automem-lab.XXXXXXXX")
for mode in compare timing capacity; do
    before=$(lab_cpu status)
    python3.12 -c 'import json,sys
s=json.loads(sys.argv[1])
if s["state"]!="inactive" or any(s["objects"].values()): sys.exit("busy or stale")' "$before"
    lab_cpu "$mode"
    for attempt in {1..250}; do
        sleep 5
        after=$(lab_cpu status)
        if python3.12 -c 'import json,sys
s=json.loads(sys.argv[1])
sys.exit(s["state"]!="inactive")' "$after"; then break; fi
    done
    python3.12 -c 'import json,sys
a,b=map(json.loads,sys.argv[1:3])
if (b["state"]!="inactive" or any(b["objects"].values()) or not b["latest"]
    or b["latest"]==a["latest"] or "-"+sys.argv[3]+"-" not in b["latest"]):
    sys.exit("inspect status before continuing")' "$before" "$after" "$mode"
    lab_cpu report > "$out/$mode.tmp"
    python3.12 -c 'import json,sys
r=json.load(sys.stdin)
if r["mode"]!=sys.argv[1] or any(r["leftovers"].values()): sys.exit("wrong report")' \
        "$mode" < "$out/$mode.tmp"
    mv "$out/$mode.tmp" "$out/$mode.json"
done
printf 'Reports saved under %s\n' "$out"
```

Read [the manifest](RESULTS.md) before comparing hardware. The VM runs the original launcher from detached read-only source. Its checks reject scorer warnings, skipped records, unequal graphs and mismatched vector payloads. The wrapper checks pins, isolation, NTP, free disk, live ports, expected rows, OOMs and cleanup. An incomplete attempt has no usable report. Keep logs, trial directories, machine identifiers and local exports outside Git.

**On failure**, inspect status before any retry. Give the owner the attempt name. If a connection drops, poll before submitting again. For a failed bind before scoring, wait for the socket to expire, confirm an empty lab and retry once. For a warning, disconnect during scoring, stale project, quota breach or repeated failure, preserve the failed attempt and use the [owner procedure](HOST.md#failed-trials). Do not relax the probe or use global Docker cleanup.

## CPU and inference contract

The local evaluation lead owns the clock, dependencies, approved input map, leases, acknowledgements and private data. The Mac runs one low-priority resident Qwen4 request through oMLX and Splash, yielding to interactive or voice use. The VM accepts **only** the pinned CPU trials above. No automatic transfer exists. Keep SQLite, private restores, traces, prompts, completions, embeddings and credentials on the Mac. Serving recall makes no generative requests.

The local team confirmed the v1 envelope in its pilot checkout. These commands run there once the inference files are present. The original host pin predates those files.

```sh
python3.12 -B -m unittest discover -s experiments/local_pilot -p 'test_inference*.py'
python3.12 -B -m experiments.local_pilot.inference.fixture
```

1. Require a preapproved local request. Match version, job ID, dataset, scope, operation, exact model revision, context version, seed, max tokens, request digest and `input:<digest>` against the locally reconstructed envelope. Reject extra fields, tools, URLs and arbitrary commands. The allowed operations are extract, reader, judge, summary and tags.
2. Use real time for leases. Block simulated dependents until a matching durable receipt exists. Accept one completion per job and current lease. Validate version, complete status, job ID, request digest and result reference. Only a synthetic receipt may include cache status, token counts, elapsed time and time to first token across a future boundary. Generated text stays local.
3. On reconnect, read the committed receipt before resubmitting. Acknowledge once. Other stores must record their idempotency key in the same transaction as the effect. An expired or superseded claim cannot commit. A warm repeat uses a new job ID with identical request content.
4. Any future transport needs its own review. Use outbound polling from the Mac, authenticated access to a loopback queue, a separate forwarding-only identity restricted to the exact destination and no admin or Docker rights. Leave current forwarding disabled. Keep private coordination local.

## Nightly operation

The [timer](automem-nightly.timer) starts a [user service](automem-nightly.service) daily at **03:00 UTC** on the existing VM. No catch-up after downtime. The dispatch unit and 20-minute deadline are shared with manual trials. Overlap rejects the second launch. A missed or rejected launch leaves the previous receipt in place, so always check its UTC date.

1. The VM makes two outbound unauthenticated HTTPS reads of the public GitHub commit endpoints for the [approved pins](RESULTS.md#reproduction-manifest). The response must equal the corresponding literal full SHA. A mismatch or unavailable API fails the run. There is no polling of branches, downloading PR code, GitHub-to-VM access or automatic promotion. The SHA lookup checks availability. Authorization comes from the operator's reviewed allowlist.
2. Run the fixed-clock comparison then the stock timing sweep. An exception stops the sequence. Capacity remains a separate manual check. The timer never calls the Mac or loads production inputs.
3. Use `lab_cpu status` to read `nightly`. Check today's `started`, `state=passed`, `phase=complete`, both run names, commit IDs, stock and grouped times. An older receipt, or `running` with an inactive unit, requires investigation. A failed stage is recorded where possible. `lab_cpu report` still means the latest individual attempt and may belong to a manual run. Full per-attempt reports stay on the VM. There is no automatic notification, public upload or log deletion.

For setup or a failed run see [timer maintenance](HOST.md#timer-maintenance). The first manual start of the actual service on 27 December 2026 completed four comparison passes and six sizing passes in 112 seconds. It left zero containers, volumes and custom networks.

## GitHub pull requests

[AutoMem #347](https://github.com/verygoodplugins/automem/pull/347) compares the product base and proposed merge on synthetic Flask requests. [Evals #117](https://github.com/verygoodplugins/automem-evals/pull/117) checks the harness, graph and seed controls. Both use ephemeral GitHub-hosted Linux runners, read-only permissions and aggregate summaries. The earlier [example](hosted-check.yml.example) is historical. Merge the reviewed workflows separately for ongoing PR coverage. The repository owner decides whether to require the checks in branch rules. See [GitHub secure use guidance](https://docs.github.com/en/actions/reference/security/secure-use).

Private execution stays separate. The owner approves full revisions, source, image digests, scope, time and spend. A trusted operator stages clean public commits independently of CI and reviews the launcher before changing the allowlist. Reject PR refs, uploaded artifacts, untrusted caches and arbitrary parameters. No self-hosted runner or extra paid resource without explicit owner approval.

## Retention and closeout

Successful trials delete disposable source and volumes. Preserve reviewed aggregates locally. The owner should review failed workspaces and private logs within seven days and remove only exported, inactive attempts. This is a proposed retention interval, with no automatic deletion. The workspace holds at most 32 GiB and jobs require at least 4 GiB free. Keep cached images while their pins are approved.

The existing project owner controls billing, access, recovery and deletion. Confirm the plan, budget ceiling and stop date in the provider console. To close, disable the timer, stop dispatch, drain the unit, export approved aggregates, check zero objects and resolve local leases. Verify independent recovery, revoke operator access and any obsolete provider or GitHub grants. Rotate any credentials a former administrator could have read. Rebuild before any more sensitive use. Only the authorized owner should delete the server, check retained storage, backups, snapshots and IPs, and confirm billing has ended. [Hetzner bills until deletion](https://docs.hetzner.com/cloud/billing/faq/).

## Optional annual replay

The default timer still runs the short comparison and sizing sweep. An administrator can
[trial the extended job](HOST.md#trial-the-annual-job) before changing any schedule.
The five operator commands stay unchanged. A GitHub merge cannot enable the job.

The extended job keeps both existing checks and then simulates 365 days at rate 0.01
with 5,000 fictional permit records. It creates a new local fixture cache and compares
the warm replay to the cold reference. Only one writer owns the disposable stores.
The [original grouped implementation](../store_shadow.py) checks eligible IDs and scores
before committing up to 128 updates at a time. The [annual check](annual.py) reads
every eligible graph and vector score back after each pass. It also checks the final
source IDs, graph, edges, evidence, ranks and cache coverage. A failed trial must start
again with empty stores. Replaying a buffered write after another writer made an edit
can publish a stale score in both stores.

Require a fresh passed receipt with all three run names, the expected revisions,
364 decay passes, 728,649 verified pairs, 4,990 surviving source pairs, 103 supported
answers and two abstentions. The initial scheduler poll accounts for the first minute.
`annual_result.replay_s` measures the warm replay. `elapsed_s` includes the other two
jobs, cold preparation, startup, checks and teardown. A slow sizing sweep can leave too
little time for the year. After four minutes the dispatcher refuses to start that phase.
The annual worker sets a 14-minute alarm around preparation and replay to leave cleanup
time before the existing 20-minute service deadline. Inspect any timeout as a failed trial.

The simulated questions use deterministic topic vectors and in-memory retrieval.
Only decay reads and writes the actual stores. These results cannot approve changes to
product recall or replace judged benchmarks. No model service, private corpus, server
flag, new daemon or connection from GitHub Actions is involved.

## Diagnosing a slow annual replay

The [profile builder](build_profile.py) prepares a one-off job for the separate
`automem-bench` service. It uses the same public AutoMem commit, cold fixture,
warm workload, daily score checks and [final acceptance criteria](run.py) as
the December 28 trial. It calls `annual.replay` directly. The custom worker owns
the stores, deadline and cleanup. It does not install code, change the timer
or replace the nightly receipt.

Use a full Git checkout with the two public eval revisions in the builder.
From the repository root, choose a new output directory outside the checkout.
Review the generated script and synthetic fixture before submitting.

```sh
lab="$HOME/.local/bin/automem-lab"
bench="$HOME/.local/bin/automem-bench"
"$lab" status
"$lab" report
"$bench" list
out="$(mktemp -d)/annual"
python3.12 -B experiments/local_pilot/lab/build_profile.py "$out"
shasum -a 256 "$out/trial.py" "$out/fixture.json"
```

With the lab idle and enough time before the nightly window, submit the
reviewed files. Save the returned job ID and use it with `status`, `watch`
and `result`. Confirm that the receipt matches the hashes and revision and
reports successful cleanup. A timed-out job has no validated annual result.

```sh
"$bench" submit db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb "$out/trial.py" \
    --fixture "$out/fixture.json" --reviewed-public --seconds 3600 --notify
```

[The worker](profile_worker.py) emits cumulative wall seconds and completed
score pairs after each 30th verified decay pass and at pass 364. Subtract
adjacent snapshots to compare intervals. The timing categories are exclusive.

| Field | Includes |
|---|---|
| `cold` | Preparing the reference and fixture cache |
| `sync` | Synchronizing changing records, links and vectors before maintenance |
| `graph_write`, `vector_write` | Grouped score updates including client overhead and waiting for each database |
| `scoring` | Remaining grouped decay work including reads, scoring, buffering and comparisons |
| `readback` | Reading both stores and checking every eligible ID and score after each pass |
| `other` | Remaining elapsed time through that checkpoint, including clock events and fixture lookups |

The last checkpoint precedes final verification. `elapsed_s` also covers that
tail. The custom runner uses private container addresses, separate CPU limits
and temporary in-memory storage. Use the profile to decide what to measure
next. Only a complete fixed-dispatcher trial can qualify the nightly schedule.

### Comparing equal-score updates

Aging records can reach the same lower bound on relevance. For a paired
experiment, generate two workers from the same checkout.

```sh
parent=$(mktemp -d)
builder=experiments/local_pilot/lab/build_profile.py
python3.12 -B "$builder" "$parent/control"
python3.12 -B "$builder" --group-equal "$parent/grouped"
cmp "$parent/control/fixture.json" "$parent/grouped/fixture.json"
```

Review and submit each separately using the procedure above. Wait for
successful cleanup before submitting the other worker. Use the same runtime
and fixture hashes, product revision, client versions and time limit.

The control sends one payload operation per eligible point. The variant
combines IDs only when the scores have identical floating-point representations
inside one existing batch. It never rounds scores, crosses batch boundaries
or skips unchanged points. This requires the single-writer fixture. No change
is made to the server or the scheduled replay.

Check the returned `group_equal` flag. Compare `calls.operations` for the
number of payload operations, `calls.vector_write` for the number of requests
and `calls.points` for their total coverage. Every group must receive a
completed response. Both runs must verify all 728,649 score pairs and pass
the same final checks. Compare elapsed time as well as vector-write time.
The `scoring` category includes the cost of grouping.
