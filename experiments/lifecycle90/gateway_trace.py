"""Read-only rank diagnostic, bundled after the frozen pilot."""


class Study:
    def __init__(self, split):
        self.rows = []
        self.examples = []
        self.calls = 0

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
        if kind not in ("dependency", "absence"):
            return
        target = required[0]
        vec = vectors[params["query"]]
        texts = [d["content"] for d in documents.values()]
        raw = sorted(texts, key=lambda s: -cosine(vectors[s], vec))
        ranks = [raw.index(target) + 1]
        depths = [5, 12, 20, 50]
        for k in depths:
            if k != 5:
                response = request(
                    "GET", "/recall", query_string={**params, "limit": k}
                )
                assert (
                    response["vector_search"]["matched"]
                    and response["state_mode"] == "current"
                )
                self.calls += 1
                rows = response["results"]
            assert 0 < len(rows) <= k
            hits = [
                i + 1 for i, r in enumerate(rows) if r["memory"]["content"] == target
            ]
            ranks.append(hits[0] if hits else None)
        self.rows.append([day, project, *ranks])
        if project in ("Atlas", "Lyric"):
            self.examples.append(
                [
                    day,
                    project,
                    [
                        [
                            r["memory"]["content"],
                            round(r["final_score"], 4),
                            {
                                s: round(r["score_components"][s], 3)
                                for s in ("vector", "keyword", "recency", "importance")
                            },
                            [rel.get("type") for rel in r.get("relations", [])],
                        ]
                        for r in rows
                        if r in rows[:5] or r["memory"]["content"] == target
                    ],
                ]
            )

    def report(self):
        assert self.calls == 120 and len(self.rows) == 40
        return {"ranks": self.rows, "examples": self.examples}
