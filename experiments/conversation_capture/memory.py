"""Small single-user tool simulator for fictional conversations, with a call log."""

import json
import re
import sys
from pathlib import Path

p = Path(__file__).parent
db = json.loads((p / "db.json").read_text())
d = json.loads(sys.argv[1])
m = db["memories"]
e = db["edges"]


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def edge(a, b, t):
    assert a in m and b in m and a != b
    assert t in (
        "RELATES_TO",
        "LEADS_TO",
        "PREFERS_OVER",
        "PART_OF",
        "REINFORCES",
        "EXEMPLIFIES",
        "DERIVED_FROM",
        "CONTRADICTS",
        "INVALIDATED_BY",
        "EVOLVED_INTO",
    )
    if [a, b, t] not in e:
        e.append([a, b, t])
    if t in ("INVALIDATED_BY", "EVOLVED_INTO"):
        m[a]["retired"] = True


def run():
    k = d["action"]
    if k == "recall":
        q = words(d.get("query", ""))
        tags = set(d.get("tags", []))
        keys = [
            i
            for i in m
            if (not m[i].get("retired") or d.get("state_mode") == "history")
            and (not tags or tags.intersection(m[i]["tags"]))
        ]
        keys.sort(key=lambda i: len(q & words(m[i]["content"])), reverse=True)
        return [
            {"id": i, **m[i], "links": [v for v in e if i in v[:2]]}
            for i in keys[: d.get("limit", 5)]
        ]
    if k == "store":
        assert "associations" not in d or db["inline"]
        i = f"m{len(m) + 1}"
        m[i] = {
            key: d[key]
            for key in ("content", "type", "tags", "importance", "confidence")
        }
        if "supersedes_memory_id" in d:
            edge(
                d["supersedes_memory_id"],
                i,
                d.get("supersede_relation", "INVALIDATED_BY"),
            )
        for a in d.get("associations", []):
            if a.get("direction", "out") not in ("in", "out"):
                raise ValueError("direction must be in or out")
            x, y = i, a["target_id"]
            edge(*((y, x) if a.get("direction") == "in" else (x, y)), a["type"])
        return {"stored": i, "links": [v for v in e if i in v[:2]]}
    if k == "associate":
        for a in d.get("associations", [d]):
            edge(a["memory1_id"], a["memory2_id"], a["type"])
        return {"ok": True}
    if k == "update":
        i = d["memory_id"]
        m[i].update(
            {k: d[k] for k in ("content", "importance", "tags", "confidence") if k in d}
        )
        return {"updated": i}
    raise ValueError(k)


try:
    result = run()
except (AssertionError, KeyError, TypeError, ValueError) as error:
    result = {"error": repr(error)}
else:
    (p / "db.json").write_text(json.dumps(db))
with (p / "calls.jsonl").open("a") as f:
    print(json.dumps([d, result]), file=f)
print(json.dumps(result))
