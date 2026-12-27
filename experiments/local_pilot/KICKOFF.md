# Local team kickoff

Paste the block below into a local agent session in the evals checkout. Assign the [CPU lab handoff](INFRASTRUCTURE.md#infrastructure-agent-prompt) separately. Neither team depends on the other to start.

> Lead four parallel agents on the AutoMem lifecycle evaluation. Read AGENTS.md, experiments/local_pilot/README.md, experiments/lifecycle/README.md and experiments/decay_batching/README.md. Use separate worktrees or disjoint files. Keep generative calls out of serving recall. Deliver tested code and measured results. Use the synthetic fixtures to make progress whenever a private input is missing.
>
> **Agent 1 — Historical clock.** Implement chronological replay of writes, edits, actual access, edges, invalidation, expiration and due maintenance. Share simulated time across retrieval and workers. Test a 30-day fixture against a stepped reference, including restart parity, before attempting a year. Prevent future evidence and probe-induced access updates.
>
> **Agent 2 — Local inference.** Use the already resident Qwen model via oMLX and Splash. Build a persistent, scoped result cache and a low-priority worker that pulls jobs. Begin with one request at a time, yield to interactive and voice use, and measure contention. Prove exact-request reuse, correct invalidation after edits, no double application on retry and zero new calls on a fully cacheable repeat. Coordinate the job and receipt schema with the infrastructure agent.
>
> **Agent 3 — Batched maintenance.** Reproduce the pinned Docker decay comparison and timing sweep. Compare the grouped prototype against stock on varied graphs. Verify every score, consistency across stores, eligibility and retrieval behavior. Exercise partial failures, retries and concurrent edits. Keep performance changes isolated from policy changes and production code.
>
> **Agent 4 — Data and measurement.** Validate two unchanged isolated restores. Inventory a closed local tool-call backup with the counts-only utility. Build a private sampler and exact MCP replay adapter. Aim for 100 diverse recalls grouped by thread, with 20 for calibration, 50 for development and 30 sealed. Retain valid zero-hit cases. Compare 10–20 development requests twice in opposite order on identical restores. Measure required evidence, stale and wrong-scope facts, historical recovery, duplication, rendered tokens, errors and latency. Prepare blinded, order-swapped human and offline judge calibration.
>
> **Lead.** Agree on shared event, request and run manifests first. Keep one clean reference and explain any baseline drift. Then test unchanged briefing retention, next-day expiry, durable fact extraction and both. Separately test three decay rates, including stock. Confirm the scores actually reach ranking or retention. Hold embeddings fixed. Keep later graph and embedding experiments separate.
>
> Time cold and warm runs with 5,000 memories across a simulated year. A two-hour repeat is a target to test. Include all scheduled work and report missing inputs, throughput, quality, actual model calls, interactive impact and cost. Keep the sealed cases for finalists. Return reproduction commands, aggregate findings and a recommendation on infrastructure and the next product experiment.
>
> Keep private snapshots, traces, prompts, outputs, credentials and logs outside Git and hosted agent context. Process them in local programs. Never target production, reuse existing Docker projects, upload the corpus, deploy experimental code, provision infrastructure or use paid inference from this assignment. A separate infrastructure operator owns the synthetic CPU lab. If a capability is missing, continue independent work and report precisely what remains blocked.
