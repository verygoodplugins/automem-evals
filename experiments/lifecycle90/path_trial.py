"""One candidate fetch shared across the paired policies. Labels only enter scoring."""

import time

from gateway import row_words, select, should_retry
from paths import needs_search, resolve
from pilot import measure


class Study:
    def __init__(self, split):
        self.rows = []
        self.extra = []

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
        old = should_retry(query, mode, rows)
        flags = [old] + [
            old or needs_search(query, mode, rows, t) for t in (False, True)
        ]
        wider = []
        corrupted = corrupt(rows)
        stress = needs_search(query, mode, corrupted, True)
        if any(flags) or stress:
            started = time.perf_counter()
            result = request("GET", "/recall", query_string={**params, "limit": 25})
            assert result["vector_search"]["matched"] and result["state_mode"] == mode
            wider = result["results"]
            assert 0 < len(wider) <= 25
            self.extra.append(round(1000 * (time.perf_counter() - started), 3))
        previous = select(query, mode, rows, wider) if old else rows
        policies = [previous] + [
            resolve(query, mode, rows, previous, wider, typed)
            for typed in (False, True)
        ]
        policies.append(
            resolve(query, mode, corrupted, previous, corrupt(wider), True)
            if stress
            else previous
        )
        original = measure(rows, required, forbidden)
        assert not original[1]
        scores = []
        for i, output in enumerate(policies):
            hit, stale, words = measure(output, required, forbidden)
            assert (
                not stale and 0 < len(output) <= 5 and output[0]["id"] == rows[0]["id"]
            )
            assert words <= original[2] <= 100
            if i:
                assert words <= scores[0][1]
            changed = [r["id"] for r in output] != [r["id"] for r in previous]
            if i in (1, 2):
                assert changed == (output != previous)
            # Original API responses can exceed the reader's allowance. A
            # replacement must fit in full without relying on truncation.
            if output != rows and i != 3:
                assert sum(map(row_words, output)) == words
            competing = 0
            if kind in ("literal", "paraphrase"):
                # Distinguish introducing the other service from retaining it.
                for row in output:
                    text = content_for_test(row)
                    if (
                        text
                        in {
                            documents[project + "/" + k]["content"]
                            for k in ("route", "manual")
                        }
                        and text != required[0]
                    ):
                        competing = 1
                if hit:
                    assert any(measure([r], required[:2], [])[0] for r in output)
            scores.append([hit, words, int(changed), competing])
        self.rows.append([day, project, kind, flags, scores, stress])

    def report(self):
        return {"pairs": self.rows, "extra_ms": self.extra}


def content_for_test(row):
    return (row.get("memory") or {}).get("content") or ""


def corrupt(records):
    """Swap membership with incidental links on synthetic subsystem targets only."""
    return [
        {
            **r,
            "relations": [
                {
                    **edge,
                    "type": "RELATES_TO" if edge["type"] == "PART_OF" else "PART_OF",
                }
                if content_for_test(edge).endswith(" subsystem.")
                else edge
                for edge in r.get("relations") or []
            ],
        }
        for r in records
    ]
