"""Follow-up to construction.py. State the subsystem explicitly in each new route."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import construction
import construction_report
import path_cases
from gateway_report import receipt
from writing_notes import opaque

INPUT = Path(__file__).with_name("writer_explicit.json")
MODES = ("automatic", "contacts", "membership")
ORIGINAL = path_cases.events


def stated(projects, split, day):
    docs, links, retired, queries = ORIGINAL(projects, split, day)
    if day == 1:
        for p in projects:
            for route, area, service in (
                ("route", p[9], p[2]),
                ("manual", p[11], p[7]),
            ):
                docs[p[0] + "/" + route]["content"] = (
                    f"{p[0]} {area} routes jobs through {service}."
                )
    return docs, links, retired, queries


def choices(mode):
    contacts = json.loads(INPUT.with_name("associations.json").read_text())
    if mode == "membership":
        contacts["1"].extend(json.loads(INPUT.read_text()))
    return {d: sorted(rows) for d, rows in contacts.items()}


def build(mode):
    assert mode in MODES
    base = construction.build("automatic" if mode == "automatic" else "agent")
    original = 'f"{name} routes jobs through {service}."'
    assert base.count(original) == 1
    base = base.replace(original, 'f"{name} {area} routes jobs through {service}."')
    if mode != "automatic":
        start = base.index("PROPOSALS = ")
        end = base.index("\n", start)
        base = base[:start] + f"PROPOSALS = {choices(mode)!r}" + base[end:]
    return base


def expected(projects, mode):
    seen = {}
    mapped = {}
    for day, rows in choices(mode).items():
        docs, _, retired, _ = stated(projects, "dev", int(day))
        for key in retired:
            del seen[opaque(key)]
        seen.update({opaque(k): k for k in docs})
        mapped[int(day)] = [(seen[a], seen[b], t) for a, b, t in rows]
    return mapped


def verify(directory, jobs):
    # Reuse the construction checks on the modified notes and exact blinded choices.
    arms = {}
    baseline = None
    for mode, job in zip(MODES, jobs, strict=True):
        fixture, splits = receipt(
            directory / (job + ".json"), build(mode).encode(), "paths.json"
        )
        run = splits["dev"]["inline"]
        print(mode, job)
        with (
            patch.object(path_cases, "events", stated),
            patch.object(
                construction_report, "proposals", lambda p, mode=mode: expected(p, mode)
            ),
        ):
            sizes, rows = construction_report.check(
                run, fixture["dev"], "automatic" if mode == "automatic" else "agent"
            )
        arms[mode] = sizes, rows
        graph = {
            day: {t: v for t, v in edges.items() if t in ("SIMILAR_TO", "PRECEDED_BY")}
            for day, edges in run["study"]["graph"].items()
        }
        if baseline is None:
            baseline, digest, native = rows, run["vector_digest"], graph
        assert run["vector_digest"] == digest and graph == native
    return arms


def compare(directory, jobs):
    """Hold the reader ceiling fixed across changes in wording as well as links."""
    old = {}
    for mode, job in zip(("automatic", "agent"), jobs[:2], strict=True):
        fixture, splits = receipt(
            directory / (job + ".json"), construction.build(mode).encode(), "paths.json"
        )
        old[mode] = construction_report.check(
            splits["dev"]["inline"], fixture["dev"], mode
        )
    new = verify(directory, jobs[2:])
    for name, (left, right) in {
        "wording alone": (old["automatic"], new["automatic"]),
        "wording with contacts": (old["agent"], new["contacts"]),
        "contacts with explicit wording": (new["automatic"], new["contacts"]),
        "adding membership": (new["contacts"], new["membership"]),
    }.items():
        totals = {}
        own_ceiling_hits = 0
        for a, b, x, y in zip(
            old["automatic"][1], new["automatic"][1], left[1], right[1], strict=True
        ):
            kind, _, _, needed, _ = a
            assert all((r[0], r[3]) == (kind, needed) for r in (b, x, y))
            if kind == "ambiguous":
                continue
            group = kind if kind in ("literal", "paraphrase", "history") else "direct"
            if kind in ("literal", "paraphrase"):
                own_ceiling_hits += construction_report.facts(
                    y[1], right[0], b[2], needed
                )[0]
            budget = min(a[2], b[2])
            u, v = [
                construction_report.facts(r[1], sizes, budget, needed)[0]
                for sizes, r in ((left[0], x), (right[0], y))
            ]
            ranks = [
                next((i for i, row in enumerate(r[1]) if row[0] == needed[0]), 5)
                for r in (x, y)
            ]
            typed = y[4] and construction_report.has_path(
                y[1], right[0], budget, needed
            )
            values = [
                1,
                u,
                v,
                int(u < v),
                int(u > v),
                int([r[0] for r in x[1]] != [r[0] for r in y[1]]),
                int(ranks[0] > ranks[1]),
                int(ranks[0] < ranks[1]),
                int(bool(typed)),
            ]
            prev = totals.setdefault(group, [0] * len(values))
            totals[group] = [i + j for i, j in zip(prev, values, strict=True)]
        print(name, "indirect hits using explicit wording allowance", own_ceiling_hits)
        print(
            name,
            "n, before, after, gained, lost, changed top-level order, first required source up, down, typed after",
            totals,
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    if sys.argv[1] == "compare":
        compare(Path(sys.argv[2]), sys.argv[3:])
    else:
        print(build(sys.argv[1]), end="")
