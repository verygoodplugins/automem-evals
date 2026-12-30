"""Reconstruct packets at matched budgets and audit edges from watched jobs."""

import json
import sys
from collections import Counter
from pathlib import Path

import construction
import path_cases
import pilot
from gateway_report import receipt
from writing_notes import opaque


def pack(packet, sizes, budget, *, typed=False):
    visible, words = [], 0
    assert 0 < len(packet) <= 5
    for row in packet:
        assert row and row[0] >= 0
        kept = []
        for idx, label in [(row[0], None), *row[1:]]:
            assert label in (None, "R", "P", "S")
            size = sizes[idx] if idx >= 0 else -idx
            if words + size <= budget:
                words += size
                if idx >= 0:
                    kept.append((idx, label) if typed else idx)
        visible.append(kept)
    return visible, words


def has_path(packet, sizes, budget, needed):
    route, owner, scope = needed
    required = {(route, None), (owner, "R"), (scope, "P")}
    visible, _ = pack(packet, sizes, budget, typed=True)
    return any(required.issubset(row) for row in visible)


def facts(packet, sizes, budget, expected):
    visible, words = pack(packet, sizes, budget)
    return int(set(expected) <= {i for row in visible for i in row}), words


def proposals(projects):
    links = json.loads((construction.HERE / "associations.json").read_text())
    assert set(links) == {str(d) for d in pilot.DAYS}
    active, answer = {}, {}
    for d in pilot.DAYS:
        docs, _, retired, _ = path_cases.events(projects, "dev", d)
        for k in retired:
            del active[opaque(k)]
        active.update({opaque(k): k for k in docs})
        day = [(active[a], active[b], t) for a, b, t in links[str(d)]]
        assert len(set(day)) == len(day)
        assert all(a != b and (a in docs or b in docs) for a, b, t in day)
        answer[d] = day
    return answer


def check(run, projects, writer):
    counts, study = run["counts"], run["study"]
    assert run["model"] == pilot.MODEL and counts["enriched"] == 200
    assert not counts.get("unexpected_embeddings") and study["writer"] == writer
    assert (
        len(run["hits"])
        == counts["api_calls"]
        == counts["vector_matches"]
        == len(study["packets"])
        == 490
    )
    explicit = proposals(projects) if writer == "agent" else {}
    ids, sizes, gold, written, retired = {}, [], set(), set(), set()
    observations = []
    for day in pilot.DAYS:
        docs, links, removed, queries = path_cases.events(projects, "dev", day)
        for k, doc in docs.items():
            ids[k] = len(ids)
            sizes.append(len(doc["content"].split()))
        retired.update(ids[k] for k in removed)
        gold.update((ids[a], ids[b], t[0] if t else "RELATES_TO") for a, b, *t in links)
        written.update((ids[a], ids[b], t) for a, b, t in explicit.get(day, []))
        raw = study["graph"][str(day)]
        edges = {(a, b, t) for t, pairs in raw.items() for a, b in pairs}
        assert all(0 <= a < len(ids) and 0 <= b < len(ids) for a, b, _ in edges)
        authored = {e for e in edges if e[2] not in ("SIMILAR_TO", "PRECEDED_BY")}
        assert authored == (gold if writer == "reference" else written)
        for _, kind, _, required in queries:
            packet, retry, score = study["packets"][len(observations)]
            needed = [ids[k] for k in required]
            hit, words = facts(packet, sizes, 100, needed)
            assert score == [hit, 0, words] and retry in (0, 1)
            if kind != "history":
                assert not any(
                    i in retired
                    for row in packet
                    for i in [row[0], *(idx for idx, _ in row[1:])]
                )
            if kind == "ambiguous":
                observations.append((kind, packet, words, None, None))
                continue
            linked = None
            if kind in ("literal", "paraphrase"):
                a, b, c = needed
                linked = (a, b, "RELATES_TO") in edges and (a, c, "PART_OF") in edges
            observations.append((kind, packet, words, needed, linked))
    assert len(observations) == 490 and len(ids) == 200
    targets = {
        ids[k] for k in ids if k.split("/")[1] in {"old", "new", "withdrawal", "print"}
    }
    responders = {e for e in gold if e[1] in targets}
    membership = {e for e in gold if e[2] == "PART_OF"}
    assert (len(responders), len(membership), len(gold)) == (40, 20, 70)
    projects_by_id = [k.split("/")[0] for k in ids]
    print(
        writer, "edges", dict(Counter(t for a, b, t in edges)), "spacy", counts["spacy"]
    )
    for kind, subset in (("responders", responders), ("membership", membership)):
        print(
            kind,
            "typed",
            len(edges & subset),
            "any directed",
            sum(any((a, b) == e[:2] for e in edges) for a, b, t in subset),
        )
    print(
        "outside gold",
        len(authored - gold),
        "wrong membership",
        sum(t == "PART_OF" for a, b, t in authored - gold),
        "cross-project",
        dict(Counter(t for a, b, t in edges if projects_by_id[a] != projects_by_id[b])),
    )
    return sizes, observations


def verify(directory, jobs):
    baseline, digest = None, None
    for writer, job in zip(construction.WRITERS, jobs, strict=True):
        fixture, splits = receipt(
            directory / (job + ".json"),
            construction.build(writer).encode(),
            "paths.json",
        )
        run = splits["dev"]["inline"]
        sizes, answers = check(run, fixture["dev"], writer)
        background = {
            day: {
                t: pairs
                for t, pairs in graph.items()
                if t in ("SIMILAR_TO", "PRECEDED_BY")
            }
            for day, graph in run["study"]["graph"].items()
        }
        if baseline is None:
            native = background
            baseline, digest = answers, run["vector_digest"]
        assert run["vector_digest"] == digest and native == background
        totals = {}
        for current, first in zip(answers, baseline, strict=True):
            kind, packet, _words, needed, linked = current
            assert kind == first[0] and needed == first[3]
            if kind == "ambiguous":
                continue
            group = kind if kind in {"literal", "paraphrase", "history"} else "direct"
            counter = totals.setdefault(group, Counter())
            hit, used = facts(packet, sizes, first[2], needed)
            before, _ = facts(first[1], sizes, first[2], needed)
            full, _ = facts(packet, sizes, 100, needed)
            assert used <= first[2] <= 100
            visible, _ = pack(packet, sizes, first[2])
            complete_path = linked and has_path(packet, sizes, first[2], needed)
            visible_ids = {i for row in visible for i in row}
            counter.update(
                route_contact=int(
                    linked is not None and set(needed[:2]) <= visible_ids
                ),
                n=1,
                hits=hit,
                full=full,
                wins=int(hit > before),
                losses=int(hit < before),
                path_in_row=int(bool(complete_path)),
                changed_rank=int([r[0] for r in packet] != [r[0] for r in first[1]]),
                words=used,
            )
        for group, counter in totals.items():
            print(group, dict(counter))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Verification requires assertions")
    verify(Path(sys.argv[1]), sys.argv[2:])
