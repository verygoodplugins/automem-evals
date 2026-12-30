"""One-file lab extension comparing three writers against the same recall policy."""

import json
import sys
from pathlib import Path

import path_bundle

HERE = Path(__file__).parent
WRITERS = ("automatic", "agent", "reference")

ENRICH = """
        import automem.enrichment.runtime_helpers as helpers
        import automem.utils.entity_extraction as entities
        with patch.object(helpers, "datetime", Clock), patch.object(dt, "datetime", Clock):
            for key in added:
                assert app.enrich_memory(ids[key]), key
                counts["enriched"] += 1
        counts["spacy"] = int(entities._get_spacy_nlp() is not None)
        assert read("MATCH (m:Memory) WHERE m.processed = true RETURN count(m)")[0][0] == len(ids)
        if WRITER == "automatic":
            links = []
        elif WRITER == "agent":
            lookup = {opaque(k):k for k in ids}
            links = [(lookup[a], lookup[b], t) for a,b,t in PROPOSALS[str(day)]]
            assert all(a not in retired and b not in retired and (a in added or b in added)
                       for a,b,t in links)
"""

AUDIT = """
        written = {e for e in pairs if e[2] not in ("PRECEDED_BY", "SIMILAR_TO")}
        assert written == explicit
        # Capture directed adjacencies, including system edges, for independent scoring.
        order = {mid:i for i,mid in enumerate(ids.values())}
        study.graph[day] = {
            kind: sorted([order[a],order[b]] for a,b,t in pairs if t==kind)
            for kind in sorted({e[2] for e in pairs})
        }
        pairs = written
"""

OBSERVE = """
class Study:
    def __init__(self, split):
        self.packets = []
        self.graph = {}

    def observe(self, request, params, rows, day, project, kind, required, forbidden,
                documents, vectors, cosine, elapsed):
        query, mode = params["query"], params["state_mode"]
        previous = should_retry(query, mode, rows)
        retry = previous or needs_search(query, mode, rows, True)
        wider = []
        if retry:
            result = request("GET", "/recall", query_string={**params, "limit":25})
            assert result["vector_search"]["matched"] and result["state_mode"] == mode
            wider = result["results"]
            assert 0 < len(wider) <= 25
        first = select(query, mode, rows, wider) if previous else rows
        output = resolve(query, mode, rows, first, wider, True)
        assert 0 < len(output) <= 5 and output[0] == rows[0]
        score = measure(output, required, forbidden)
        assert not score[1] and score[2] <= measure(rows, required, forbidden)[2] <= 100
        positions = {doc["content"]: i for i,doc in enumerate(documents.values())}
        assert len(positions) == len(documents)
        packet = []
        for row in output:
            visible = [positions[content(row)]]
            for edge in row.get("relations") or []:
                if content(edge):
                    # Enrichment can shorten inline text to one sentence. Charge its
                    # actual words, but never credit a fragment as a complete source.
                    text = content(edge)
                    label = {"RELATES_TO": "R", "PART_OF": "P"}.get(edge["type"], "S")
                    visible.append([positions.get(text, -len(text.split())), label])
            packet.append(visible)
        self.packets.append([packet, int(retry), score])

    def report(self):
        return {"packets":self.packets, "graph":self.graph, "writer":WRITER}
"""


def build(writer):
    assert writer in WRITERS
    code = path_bundle.build("paths")
    start = code.index('"""One candidate fetch')
    end = code.index('"""Fresh wording,')
    proposals = {}
    if writer == "agent":
        proposals = json.loads((HERE / "associations.json").read_text())
    defs = f"WRITER = {writer!r}\nPROPOSALS = {proposals!r}\n"
    source = (HERE / "writing_notes.py").read_text()
    defs += source[source.index("def opaque") : source.index("def batches")]
    code = code[:start] + defs + OBSERVE + code[end:]
    for marker, body in [
        ('        if arm in ("inline", "written", "cluster", "decay"):', ENRICH),
        ("        assert pairs == explicit", AUDIT),
    ]:
        assert code.count(marker) == 1
        code = code.replace(marker, body + marker)
    compile(code, "<construction>", "exec")
    return code


if __name__ == "__main__":
    print(build(sys.argv[1]), end="")
