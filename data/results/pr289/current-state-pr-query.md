# Current-state recall eval - pr289-pr-query

- endpoint: `http://localhost:8291`
- run_tag: `pr170-current-state-eval-1e580e3808`
- current_only: `default`
- expectation: `current`
- probes passed: 6/6

## Memory IDs

- `active_editor`: `5c2c182e-fc1f-46b7-9744-b7b745423181`
- `budget_counterpoint`: `7e9176dd-82f1-454d-8242-00085b2dfd65`
- `budget_source`: `fc890b7b-d1aa-4971-90ab-aa42c0c1c170`
- `current_deploy`: `c787cc9d-c92d-4ffe-9ba4-93f70c023cca`
- `current_tracker`: `ec4c9cca-2bd7-4bff-88ab-7e3e3bad9289`
- `expired_editor`: `c9c0bc0a-3cb2-42f0-8f2c-a06e96fcd069`
- `future_editor`: `fe0b1d1f-9625-4e51-82b7-ed08de178106`
- `gated_current_plan`: `ad782a99-26e1-4a31-8221-f4fa8d6dc701`
- `gated_old_plan`: `f6202ea8-f80e-4e02-83c5-cc2221285e14`
- `legacy_tracker`: `eac200a4-d92b-4f21-acb3-7b933e4e111d`
- `old_deploy`: `9c357188-c1b0-4b18-b3c3-d98e097e33ba`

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

Params: `{"tags":["pr170-current-state-eval-1e580e3808","temporal"],"tag_mode":"all","limit":10,"query":"PR170 eval favorite editor","state_debug":true}`
1. PR170 eval active current preference: favorite editor is Zed.

### invalidated-replacement

Params: `{"tags":["pr170-current-state-eval-1e580e3808","supersession"],"tag_mode":"all","limit":10,"query":"PR170 eval project tracker","state_debug":true}`
1. PR170 eval current tracker: project tracker is Linear.

### evolved-replacement

Params: `{"tags":["pr170-current-state-eval-1e580e3808","evolution"],"tag_mode":"all","limit":10,"query":"PR170 eval deploy target","state_debug":true}`
1. PR170 eval current deploy target: deploy target is Railway.

### replacement-respects-tag-filter

Params: `{"tags":["pr170-current-state-eval-1e580e3808","gated-old"],"tag_mode":"all","limit":10,"query":"PR170 eval billing plan","state_debug":true}`

### contradiction-not-suppressed

Params: `{"tags":["pr170-current-state-eval-1e580e3808","contradiction"],"tag_mode":"all","limit":10,"query":"PR170 eval lunch budget","state_debug":true}`
1. PR170 eval contradiction source: lunch budget is 100 dollars.
2. PR170 eval contradiction counterpoint: lunch budget is 200 dollars.

### history-opt-out

Params: `{"tags":["pr170-current-state-eval-1e580e3808","temporal"],"tag_mode":"all","limit":10,"current_only":false,"query":"PR170 eval favorite editor","state_debug":true}`
1. PR170 eval expired stale preference: favorite editor was Vim.
2. PR170 eval future preference: favorite editor will be Nova.
3. PR170 eval active current preference: favorite editor is Zed.

## Cleanup

- deleted_count: 11
