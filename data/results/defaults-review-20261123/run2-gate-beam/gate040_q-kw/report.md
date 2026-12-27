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
| pass_rate | 73.8% |
| mean_proxy_score | 0.5877 |
| mean_rubric_overlap | 0.4233 |
| source_chat_hit_rate | 83.1% |
| abstention_evidence_absence_rate | 0.0% |

## By Ability

| ability | n | pass | proxy | rubric | source hit | abstention absent |
|---|---:|---:|---:|---:|---:|---:|
| abstention | 40 | 0.0% | 0.0000 | 0.6561 | n/a | 0.0% |
| contradiction_resolution | 40 | 100.0% | 0.7427 | 0.3567 | 100.0% | n/a |
| event_ordering | 40 | 65.0% | 0.6286 | 0.5965 | 65.0% | n/a |
| information_extraction | 40 | 95.0% | 0.7526 | 0.4564 | 95.0% | n/a |
| instruction_following | 40 | 45.0% | 0.3948 | 0.3120 | 45.0% | n/a |
| knowledge_update | 40 | 97.5% | 0.7592 | 0.4356 | 97.5% | n/a |
| multi_session_reasoning | 40 | 100.0% | 0.7567 | 0.3917 | 100.0% | n/a |
| preference_following | 40 | 60.0% | 0.4967 | 0.3293 | 61.5% | n/a |
| summarization | 40 | 75.0% | 0.6010 | 0.3361 | 83.3% | n/a |
| temporal_reasoning | 40 | 100.0% | 0.7451 | 0.3628 | 100.0% | n/a |

## Caveats

- No answerer model or judge model is invoked.
- Source-chat hits are only scored when BEAM question metadata names source chat IDs.
- Rubric overlap is token overlap over retrieved memory text, not semantic judgment.
- Treat Graphonomous/Hindsight numbers as retrieval-proxy context only.
