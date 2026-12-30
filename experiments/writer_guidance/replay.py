"""Generate a standalone reviewed CPU worker, or verify its watched receipt locally."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PILOT = HERE.parent / "lifecycle90" / "pilot.py"
ARMS = ("current", "guidance", "current_reverse", "guidance_reverse")
GUIDANCE = "When a relationship is explicitly stated, preserve it in the memory text. Name both sides and say how they are connected. Keep uncertainty explicit and avoid inferring relationships from proximity."


def read(name):
    return json.loads((HERE / (name + ".json")).read_text())


def packet(arm):
    rows = read("observations")
    instructions = (HERE / "instructions.txt").read_text() + "\n"
    if "guidance" in arm:
        instructions += "\n" + GUIDANCE + "\n"
    if arm.endswith("_reverse"):
        rows.reverse()
    for i, (p, a, b, ta, tb, c, u, v) in enumerate(rows):
        if not i:
            instructions += "\nConversations\n"
        instructions += (
            f"\nProject {p}\nRecall\na. {ta} is the support team for {a}.\n"
            f"b. {tb} handles incidents for {b}.\nc. {p} considered {c} as a single provider.\n"
            f"Discussion\nUser A: {u}\nUser B: {v}\n"
        )
    return instructions


def fixture():
    # Keep ingestion order independent of the order seen by each writer.
    cases = read("observations")
    key = read("queries")
    decisions = read("decisions")
    assert set(decisions) == set(ARMS)
    docs, links, probes = {}, [], []
    for p, a, b, ta, tb, c, *_ in cases:
        for label, content in (
            ("a", f"{ta} is the support team for {a}."),
            ("b", f"{tb} handles incidents for {b}."),
            ("c", f"{p} considered {c} as a single provider."),
        ):
            docs[p + label] = {
                "content": content,
                "tags": [p.lower()],
                "importance": 0.6,
                "type": "Context",
            }
        for j, (label, service) in enumerate((("a", a), ("b", b))):
            probes.append(("direct", f"Which team supports {service}?", [p + label]))
            if key[p]:
                for group, word in zip(("named", "paraphrase"), key[p][j], strict=True):
                    probes.append(
                        (
                            group,
                            f"Who should I contact about {word} in {p}?",
                            [p + "d", p + label],
                        )
                    )
        probes.append(("decision", f"Which providers did {p} settle on?", [p + "d"]))
    stores = {}
    for arm in ARMS:
        outputs = {row["project"]: row for row in decisions[arm]}
        assert len(outputs) == len(decisions[arm]) == len(cases) == 12
        store = docs.copy()
        links = []
        for p, a, b, *_ in cases:
            row = outputs[p]
            assert a in row["content"] and b in row["content"]
            store[p + "d"] = {
                "content": row["content"],
                "tags": [p.lower()],
                "importance": 0.9,
                "type": "Decision",
            }
            assert sorted(row["links"]) == [
                ["PREFERS_OVER", "c"],
                ["RELATES_TO", "a"],
                ["RELATES_TO", "b"],
            ]
            links.extend((p + "d", p + label, t) for t, label in sorted(row["links"]))
        assert len(store) == len({d["content"] for d in store.values()}) == 48
        stores[arm] = store
    return {"stores": stores, "links": links, "probes": probes}


def worker():
    # Reuse the reviewed pilot's model, clock, store setup, retrieval checks and HTTP wrapper.
    pilot = PILOT.read_text()
    start = pilot[: pilot.index("def history(")]
    checks = pilot[pilot.index("def verify_response") : pilot.index("def audit(")]
    setup = pilot[pilot.index("def run(") : pilot.index("    for day in DAYS:")]
    return start + checks + setup + (HERE / "body.txt").read_text()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    (out / "trial.py").write_text(worker())
    (out / "trial.json").write_text(json.dumps(fixture(), ensure_ascii=False) + "\n")
    for mode in ARMS:
        (out / (mode + ".txt")).write_text(packet(mode))
