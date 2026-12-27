# Local result cache and pull worker

The replay coordinator waits for offline work. Serving recall never imports a generator. The worker uses Python 3.12 and SQLite on one host. It opens no listener. No daemon is installed by these commands.

## Reproduce

From the checkout root, run the tests and the synthetic handoff fixture. Both work with networking disabled and no model.

```sh
python3.12 -B -m unittest discover -s experiments/local_pilot -p 'test_inference*.py'
python3.12 -B -m experiments.local_pilot.inference.fixture
```

The fixture emits a public synthetic v1 job and receipt. It discards the reply before acknowledgement, reopens the ledger, applies one acknowledgement, rejects a duplicate, and verifies that a new job reuses the saved output. The tests also exercise a lease expiring during generation, invalid responses, mid-stream disconnects, changes to a source or neighborhood, overlapping workers, pressure signals and stale receipts.

The following separate probe uses the **already resident** model. Run only on the designated Mac during idle time. It does make short synthetic requests. It sends nothing to AutoHub, never selects a different model and never supplies a remote fallback.

```sh
nice -n 10 python3.12 -B -m experiments.local_pilot.inference.probe --resident-synthetic-only
```

## Handoff to the CPU lab

Use [fixture.py](fixture.py) as the v1 conformance example for the [infrastructure handshake](../INFRASTRUCTURE.md#handshake-with-local-inference). Only synthetic inputs and synthetic receipts may cross this boundary. Remote transport, authentication and provisioning remain with the separate infrastructure operator. The current queue runs on local disk. Do not mount SQLite across the network, expose an HTTP endpoint on the Mac or grant public CI access.

1. The coordinator authorizes the dataset, scope and exact model revision. Use a fresh, owner-only directory outside Git. Each partition has its own SQLite file under that directory. The caller chooses the generator and schema validator in trusted code. No job can specify code, a URL, a model endpoint or a tool call.
2. Stage approved requests locally. The v1 job envelope includes `dataset`, `scope`, `version`, `job_id`, `operation`, `model_revision`, `context_version`, `request_digest`, `input_ref`, `seed` and `max_tokens`. Operations are `extract`, `reader`, `judge`, `summary` and `tags`. The two sampling fields may be null for deterministic fixtures. `input_ref` must equal `input:<request_digest>`. It is an opaque key. A receiving adapter must look up a preapproved request locally and call `submit(job_id, request, envelope=job)` to check all fields before queuing. Transport authentication is still required. A digest alone grants no permission.
3. Real time governs lease expiry. The ledger issues a fresh random token per claim. Conflicting claims and superseded tokens cannot commit. A successful completion and the entire validated result are committed in one SQLite transaction with WAL and full synchronization. A crash before this commit can repeat computation. Losing a reply after this commit only requires rereading the receipt. A cache miss or deferral leaves the dependent simulated event blocked.
4. Send only `receipt.envelope()` across a synthetic transport. It omits generated text and contains `version`, `status=complete`, `job_id`, `request_digest`, `result_ref`, `cache_hit`, `prompt_tokens`, `completion_tokens`, `elapsed_s` and `ttft_s`. Token counts on hits describe the original output. New model work for a hit is zero. Elapsed time excludes the final commit, external queue wait and retries. Use coordinator wall time for the performance budget.
5. The coordinator verifies the job, digest and result reference against the durable local receipt. `acknowledge(receipt)` returns true once. For effects in another store, record an idempotency key there in the same transaction as the effect. The local acknowledgement cannot make an unrelated graph write atomic. A disconnected coordinator resumes with `receipt(job_id)`. A missing completion yields `None` and invalid output raises `InvalidOutput`.

The request digest is SHA-256 over UTF-8 compact JSON with sorted object keys and preserved array order. It includes the protocol version, dataset, scope, model revision and all [Request](worker.py) fields. Supply the actual rendered input, source revision, ordered neighborhood versions, simulated date or other time inputs that affect the prompt, schema version, context version, sampling settings, seed and sample number. Include tool definitions as inert identity data when applicable. The live adapter accepts no tools. Changing a validator or output schema requires a schema version bump. Distinct stochastic repeats use distinct samples. Never include a policy label or job ID solely to force cache separation. Include policy inputs that actually change the request.

## Running one background process

Construct a `PilotWorker` in the coordinator and one in a low-priority process using the same private directory, partition and exact model revision. Run the background process with `nice -n 10`. Pass `ResidentQwen()` as `generate`, its `model_revision` to the worker, and its `settings` unchanged to each request. Use a separate queue scope for each validation contract. Use a deterministic callable returning `Generated` for fixture tests.

- The coordinator calls `submit` and polls `receipt`. Keep simulated time fixed while the job is pending. The coordinator owns job IDs, dependency order and checkpoints.
- The worker calls `serve(stop_event, validate=validator)` with a threading or multiprocessing event. Set the event to drain the current job and stop. `pull(validate=validator)` processes at most one job. Queued maintenance precedes experiments in the same partition. A busy model raises `Deferred`. The service backs off to 30 seconds. Truncated and invalid outputs fail the job without adding a cache entry. Investigate failures before resubmitting a new job.
- The single-process alternative `run(job_id, request, validate=validator)` submits and completes a dependent job synchronously. Retry the same ID on `Deferred`. Replaying an already completed ID recovers the original receipt. Use new IDs to measure warm replay. Cached results require no generation lease. Inspect `stats()` for pending jobs, completed results, failures, retries via attempt counts, acknowledgements and cache hits.
- The caller manages cache lifetime and disk quota. Keep the queue, sidecar files and snapshots private. End users with access to the files can read the stored prompts and results. The owner-only directory is the access boundary. A worker can release its idle SQLite connection with `close()`.

## Resident model controls and measured limits

On 27 December 2026 the local service reported oMLX 0.8.9 with only Qwen4-35B-A3B-oQ4e-splash pinned and loaded. The installed Splash build reported 1.9.1. The adapter checks both oMLX status endpoints and normal macOS memory pressure, requires a one-second quiet window and holds a user-wide file lock during a generation. It uses a fixed loopback HTTP client without redirects or proxies. The prompt limit is 8,192 bytes and the output limit is 64 tokens. Temperature is zero, top-p one, top-k zero, requested seed 42 and thinking disabled. Seed enforcement inside the backend was not independently checked. The model revision includes the installed Splash binary, oMLX version, model settings, model metadata, tokenizer, template files, and the seven content-addressed weight blob IDs with sizes and modification times. The probe did not reread 35 GB of weights or verify the loaded GPU bytes.

The synthetic probe used a two-token foreground reply while one short background generation began streaming. Five alternating pairs gave these timings.

| Foreground measure | Idle | Overlap |
| --- | ---: | ---: |
| Median first token | 41.60 ms | 44.32 ms |
| Slowest first token | 52.63 ms | 99.66 ms |
| Median completion | 56.66 ms | 67.16 ms |

The complete-output cache returned the repeated request in 4.48 ms with zero new calls. The initial job took 1,090.75 ms including the one-second idle check. The background stream observed overlap and yielded in one pair. Admission checks cannot guarantee preemption. The adapter polls activity between streamed events at roughly 100 ms intervals. It closes the connection if it observes competing work. Short requests can finish between samples, and disconnect does not guarantee immediate GPU cancellation. The model can also change state between the status check and the HTTP request.

These figures cover a tiny, warm-prompt interactive proxy. Voice capture, real AutoHub turns, long prompts, sustained throughput, server queue history and eviction counts remain unmeasured. Keep one background request and require more representative latency and pressure measurements before increasing the load. Do not use the same generator as the only judge of its own extraction quality.
