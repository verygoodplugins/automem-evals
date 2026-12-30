"""Paired retrieval experiment. All labels stay on the scoring side of the selector."""

import time

from gateway import select, should_retry
from pilot import measure


class Study:
    def __init__(self, split):
        self.records = []
        self.retries = []
        self.wide_only = []

    def observe(
        self,
        request,
        params,
        rows,
        day,
        project,
        kind,
        required,
        forbidden,
        documents,
        vectors,
        cosine,
        elapsed,
    ):
        query, mode = params["query"], params["state_mode"]
        original = measure(rows, required, forbidden)
        retry = should_retry(query, mode, rows)
        output = rows
        if retry:
            start = time.perf_counter()
            result = request("GET", "/recall", query_string={**params, "limit": 25})
            assert result["vector_search"]["matched"] and result["state_mode"] == mode
            wider = result["results"]
            assert 0 < len(wider) <= 25
            output = select(query, mode, rows, wider)
            self.retries.append(round((time.perf_counter() - start) * 1000, 3))
            self.wide_only.append(measure(wider[:5], required, forbidden))
        score = measure(output, required, forbidden)
        assert 0 < len(output) <= 5 and score[2] <= original[2] <= 100
        assert output[0] == rows[0]
        self.records.append(
            [
                day,
                project,
                kind,
                original,
                score,
                int(retry),
                int(output != rows),
                len(output),
            ]
        )

    def report(self):
        return {"pairs": self.records, "extra_ms": self.retries, "wide": self.wide_only}
