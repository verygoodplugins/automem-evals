# BEAM retrieval-proxy report - sweep-beam100k

This is a deterministic AutoMem /recall proxy, not an official BEAM score.

## Run

| field | value |
|---|---|
| tier | 100K |
| source | cache |
| dataset | Mohammadta/BEAM |
| conversations | 20 |
| memories | 29902 |
| associations | 29882 |
| recall_limit | 50 |

## Overall

| metric | value |
|---|---:|
| questions | 400 |
| pass_rate | 74.5% |
| mean_proxy_score | 0.5949 |
| mean_rubric_overlap | 0.4292 |
| source_chat_hit_rate | 83.9% |
| abstention_evidence_absence_rate | 0.0% |

## By Ability

| ability | n | pass | proxy | rubric | source hit | abstention absent |
|---|---:|---:|---:|---:|---:|---:|
| abstention | 40 | 0.0% | 0.0000 | 0.6561 | n/a | 0.0% |
| contradiction_resolution | 40 | 100.0% | 0.7435 | 0.3587 | 100.0% | n/a |
| event_ordering | 40 | 75.0% | 0.7037 | 0.6344 | 75.0% | n/a |
| information_extraction | 40 | 95.0% | 0.7569 | 0.4674 | 95.0% | n/a |
| instruction_following | 40 | 40.0% | 0.3626 | 0.3066 | 40.0% | n/a |
| knowledge_update | 40 | 97.5% | 0.7592 | 0.4356 | 97.5% | n/a |
| multi_session_reasoning | 40 | 97.5% | 0.7417 | 0.3919 | 97.5% | n/a |
| preference_following | 40 | 62.5% | 0.5131 | 0.3327 | 64.1% | n/a |
| summarization | 40 | 77.5% | 0.6258 | 0.3526 | 86.1% | n/a |
| temporal_reasoning | 40 | 100.0% | 0.7426 | 0.3565 | 100.0% | n/a |

## Caveats

- No answerer model or judge model is invoked.
- Source-chat hits are only scored when BEAM question metadata names source chat IDs.
- Rubric overlap is token overlap over retrieved memory text, not semantic judgment.
- Treat Graphonomous/Hindsight numbers as retrieval-proxy context only.
