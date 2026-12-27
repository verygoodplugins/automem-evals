# Current-state recall eval - pr289-pr-off

- endpoint: `http://localhost:8291`
- run_tag: `pr170-current-state-eval-1e1c1b2639`
- current_only: `default`
- expectation: `current`
- probes passed: 6/6

## Memory IDs

- `active_editor`: `c07e8274-cfec-4606-9368-433322ce7c8b`
- `budget_counterpoint`: `df3397b6-bbd2-4ec0-bcda-7d46d0688475`
- `budget_source`: `faa003c5-ef92-45bc-9701-3a8b2cc908b0`
- `current_deploy`: `96af3323-2d04-4da6-b767-f9618e9cb68b`
- `current_tracker`: `592a3ae6-91d2-4cf2-997f-a4dd2f243b92`
- `expired_editor`: `d14057ef-7380-44ef-889b-a9c222fef8b3`
- `future_editor`: `f7d196e0-9888-4341-8668-e51f28f0cec1`
- `gated_current_plan`: `83610771-bfc7-4a9e-9a9b-e93c626aa647`
- `gated_old_plan`: `1e27fdb1-60fe-431e-a715-4d6461c82a4b`
- `legacy_tracker`: `1345f4e9-9c95-4c96-bf77-26926cafbd3d`
- `old_deploy`: `a17deb12-d0b9-4549-91c8-71adfa0f65a2`

## Probe Summary

| Probe | Expect | Status | Missing | Unexpected | Suppressed | Returned keys |
|---|---|---|---|---|---:|---|
| temporal-validity | current | PASS | - | - | 2 | active_editor |
| invalidated-replacement | current | PASS | - | - | 1 | current_tracker |
| evolved-replacement | current | PASS | - | - | 1 | current_deploy |
| replacement-respects-tag-filter | current | PASS | - | - | 1 | - |
| contradiction-not-suppressed | current | PASS | - | - | 0 | budget_source, budget_counterpoint |
| history-opt-out | unfiltered | PASS | - | - | 0 | active_editor, expired_editor, future_editor |

## Top Results

### temporal-validity

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","temporal"],"tag_mode":"all","limit":10,"query":"PR170 eval favorite editor","state_debug":true}`
1. PR170 eval active current preference: favorite editor is Zed.

### invalidated-replacement

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","supersession"],"tag_mode":"all","limit":10,"query":"PR170 eval project tracker","state_debug":true}`
1. PR170 eval current tracker: project tracker is Linear.

### evolved-replacement

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","evolution"],"tag_mode":"all","limit":10,"query":"PR170 eval deploy target","state_debug":true}`
1. PR170 eval current deploy target: deploy target is Railway.

### replacement-respects-tag-filter

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","gated-old"],"tag_mode":"all","limit":10,"query":"PR170 eval billing plan","state_debug":true}`

### contradiction-not-suppressed

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","contradiction"],"tag_mode":"all","limit":10,"query":"PR170 eval lunch budget","state_debug":true}`
1. PR170 eval contradiction source: lunch budget is 100 dollars.
2. PR170 eval contradiction counterpoint: lunch budget is 200 dollars.

### history-opt-out

Params: `{"tags":["pr170-current-state-eval-1e1c1b2639","temporal"],"tag_mode":"all","limit":10,"current_only":false,"query":"PR170 eval favorite editor","state_debug":true}`
1. PR170 eval expired stale preference: favorite editor was Vim.
2. PR170 eval future preference: favorite editor will be Nova.
3. PR170 eval active current preference: favorite editor is Zed.

## Cleanup

- deleted_count: 11
