"""Offline audit of the recorded three-way study. No services or model keys needed."""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
ARMS = {"baseline": "ad", "guidance": "be", "inline": "cf"}
PROBES = ("handoff_sources", "page", "fix", "preference", "primary", "secondary")


def audit(lane, data):
    mem = data["memories"]
    project = "Marlin" if lane in "abc" else "Kestrel"
    assert data["project"] == project
    assert len(mem) == 8
    seed = json.loads((HERE.parent / "traces.json").read_text())
    old = seed["a" if project == "Marlin" else "b"]["db"]["memories"]
    for ix in range(1, 6):
        key = f"m{ix}"
        assert all(mem[key][f] == old[key][f] for f in ("type", "content", "tags"))
    assert [k for k, v in mem.items() if v["retired"]] == ["m1"]
    active = {v["type"]: k for k, v in mem.items() if not v["retired"]}
    decision, fix, pref = (active[k] for k in ("Decision", "Insight", "Preference"))
    roles = (("Haze", "renew", "Junco", "signup"), ("invoice", "retry"), "range")
    if project == "Kestrel":
        roles = (
            ("Wick", "export", "Pylon", "thumbnail"),
            ("signed", "URL"),
            "relative",
        )
    for key, words in zip(
        (decision, fix, pref), (roles[0], roles[1], [roles[2]]), strict=True
    ):
        assert all(w.lower() in mem[key]["content"].lower() for w in words)
    # Presence checks complement the manual read of meaning, direction and uncertainty.
    edges = {(a, b, t) for a, b, t, _ in data["edges"]}
    assert len(edges) == len(data["edges"])
    totals = Counter()
    for a, b, t in [
        (decision, "m2", "PREFERS_OVER"),
        ("m5", fix, "LEADS_TO"),
        ("m1", pref, "INVALIDATED_BY"),
    ]:
        totals[t] += (a, b, t) in edges
    totals["contacts"] = sum(
        any({a, b} == {decision, contact} for a, b, _ in edges)
        for contact in ("m3", "m4")
    )
    stores = set()
    assert len(data["stages"]) == 3
    for stage, record in enumerate(data["stages"]):
        calls = record["calls"]
        assert record["answer"].strip()
        for i, (name, args, result) in enumerate(calls):
            if stage == 2:
                assert name == "recall_memory"
                if (
                    not args.get("exhaustive")
                    and args.get("state_mode") != "history"
                    and args.get("current_only", True)
                ):
                    assert "m1" not in result
                totals["reader"] += 1
            else:
                totals[name] += 1
            if name == "store_memory":
                key = result["memory_id"]
                stores.add(key)
                assert args["content"] == mem[key]["content"]
                if args.get("associations"):
                    assert lane in ARMS["inline"]
                if lane in ARMS["inline"] and key in (decision, fix):
                    totals["eligible"] += 1
                    totals["inline"] += bool(args.get("associations"))
                totals["verified"] += any(
                    n == "recall_memory" and key in r for n, _, r in calls[i + 1 :]
                )
            elif name == "associate_memories":
                assert result["success"]
            else:
                assert name == "recall_memory" and set(result) <= mem.keys()
    assert stores == {"m6", "m7", "m8"}
    totals["http_writes"] = sum(data["requests"].values())
    assert len(data["packets"]) == len(data["questions"]) == len(PROBES)
    for packet in data["packets"]:
        assert 0 < len(packet) <= 5
        for row in packet:
            assert row and row[0] in mem
            for key in row:
                if isinstance(key, int):
                    assert key < 0
                else:
                    assert not mem[key]["retired"]
    return totals, [
        (decision, "m3", fix, pref),
        (decision, "m3"),
        (fix,),
        (pref,),
        ("m3",),
        ("m4",),
    ]


def pack(data, index, budget):
    # Same convention as writer_guidance/score.py. A shortened segment costs
    # context but cannot count as a complete source.
    visible, words = set(), 0
    for row in data["packets"][index]:
        for key in row:
            size = (
                -key
                if isinstance(key, int)
                else len(data["memories"][key]["content"].split())
            )
            if words + size <= budget:
                words += size
                if isinstance(key, str):
                    visible.add(key)
    return visible, words


def report():
    data = json.loads((HERE / "traces.json").read_text())
    assert set(data) == set("abcdef")
    counts, required = {}, {}
    for k, row in data.items():
        counts[k], required[k] = audit(k, row)
    for arm, pair in ARMS.items():
        totals = sum((counts[k] for k in pair), Counter())
        adoption = "unavailable"
        if arm == "inline":
            adoption = f'{totals["inline"]}/{totals["eligible"]}'
        print(arm, dict(totals), "inline adoption", adoption)
    for group in ("abc", "def"):
        assert all(data[k]["questions"] == data[group[0]]["questions"] for k in group)
        for i, label in enumerate(PROBES):
            ceiling = min(pack(data[k], i, 100)[1] for k in group)

            def hits(limit):
                return "".join(
                    str(int(set(required[k][i]) <= pack(data[k], i, limit)[0]))
                    for k in group
                )

            print(
                data[group[0]]["project"],
                label,
                ceiling,
                hits(ceiling),
                hits(100),
                hits(10000),
            )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    report()
