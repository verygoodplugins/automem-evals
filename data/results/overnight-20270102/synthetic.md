# Local CI comparison

Lifecycle and graph · 70 synthetic requests per revision

| Metric | Base | Proposed merge | Change |
| --- | ---: | ---: | ---: |
| Complete current evidence | 100.00% | 100.00% | +0.00pp |
| Complete historical evidence | 100.00% | 100.00% | +0.00pp |
| Current responses with stale or future evidence | 0.00 | 0.00 | +0.00 |
| Wrong-scope responses | 0.00 | 0.00 | +0.00 |
| Responses with duplicate IDs | 0.00 | 0.00 | +0.00 |
| Mean HTTP response | 1592.56 B | 1592.63 B | +0.07 B |
| In-process p95 | 0.77 ms | 0.77 ms | -0.00 ms |

**Passed**
Flask test client with in-memory stores. Size and latency are informational.
