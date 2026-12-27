# Controlled retrieval and maturation

The [run report](../data/results/controlled/README.md) and
[reproduction guide](../experiments/controlled/README.md) tie the raw-history comparison
to the shared controlled-evaluation contract. The first run uses local vectors, a pinned
public-data canary and original synthetic probes. It consumes no paid API budget.

## Local lifecycle follow-up

The [lifecycle controls](../experiments/lifecycle/README.md) isolate decay, expiry, extraction, graph formation and response formatting. Keeping a handwritten fact and expiring its briefing recovered all five current answers, unique details and historical originals in the top five. Expiry alone hid every unique detail on current requests. The [private pilot](../experiments/local_pilot/README.md) tests whether this survives automatic extraction on a representative workload. The controlled trials do not establish production performance.

## Decay batching follow-up

The [synthetic decay probe](../experiments/decay_batching/README.md) measures one maintenance pass with a cold relationship cache. Prefetching counts and grouping writes preserved every graph and vector score within the stated tolerances on a 2,500-record chain. The [offline calculator](../experiments/decay_batching/replay-cost.html) separates this projection from inference work. The next steps are the [clock, result cache and batching safety tests](../experiments/local_pilot/README.md#three-implementation-priorities). The [CPU lab](../experiments/local_pilot/INFRASTRUCTURE.md) can start independently on public fixtures.

## Integration references

- #49 supplies the MemDelta schema, BEAM ablation flags and write accounting. #79
  describes the later judged comparison. The retrieval canary adds raw cosine, C0, C1,
  C2 and RRF over the same verbatim, chronologically eligible sessions. A cold profile
  determines when to run maintenance. C0 through C2 determine which graph operations run.
- #60 and #66 supply the isolated ForgetEval and PrecisionMemBench adapters and tests.
  Their original pinned replay instructions remain separate from this run. #88 and #96
  add explicit Memora predecessor handling and a lifecycle scenario. #98 adds the
  preference scorer fixture and validation checks. Historical reports belong to their
  original PRs.
- #34 supplies the labelled-chain Node pilot. The current upstream layout and loopback
  safeguards are reflected locally. The Python experiment evaluates source-session
  histories independently. #113 and #115 supply the DC-Bench and Tether feasibility notes.
  DC-Bench uses pinned public data. Dependency tests use original synthetic claims.

The local integration leaves GitHub review status and merge decisions unchanged.
