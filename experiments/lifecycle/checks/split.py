"""Add hand-labelled durable notes to the paired expiry test. This is an upper bound."""

from replay import topics, earlier, v, lab, date, dump, mature, vstr
from live import link

notes = [
    "Nell handled the new policy for John's car as his insurance agent.",
    "Finn tested Orion's telescope mount.",
    "Mia designed irrigation for the Saffron greenhouse.",
    "Ali installed Delta's office badges.",
    "Ren scouted the venue for the Helix art co-op.",
]


def arm(expire, split, weight):
    with lab("enriched", weight) as (call, read, ids, add, step):
        for day in range(5):
            for i, (name, answer, todo, detail, _, _) in enumerate(topics):
                s = f"Daily context briefing. {earlier[day]} priorities for {name}. Today, {todo}."
                if day == 2:
                    s += " Site notes confirm " + detail + "."
                add(
                    f"brief{i}-{day}",
                    s,
                    day + i / 24,
                    v(s),
                    kind=None,
                    imp=0.7,
                    tags=["daily-context", f"project-{i}"],
                    extra={"t_invalid": date(day + 1)} if expire else {},
                )
        for i, (name, answer, _, _, _, _) in enumerate(topics):
            add(
                "answer" + str(i),
                answer,
                6 + i / 24,
                v(answer),
                kind="Decision",
                imp=0.7,
                tags=["decision", f"project-{i}"],
            )
            if split:
                note = notes[i]
                add(
                    "fact" + str(i),
                    note,
                    2 + i / 24,
                    v(note),
                    kind="Context",
                    imp=0.5,
                    tags=["fact", f"project-{i}"],
                )
                link(call, ids, [("fact" + str(i), f"brief{i}-2", "DERIVED_FROM")])
        mature(call, "enriched", date(7))
        decode = {val: key for key, val in ids.items()}

        def probe():
            results = {}
            for j, (name, answer, todo, detail, now, hist) in enumerate(topics):
                for kind, q, gold, mode in [
                    ("now", now, [f"answer{j}"], "current"),
                    ("unique_detail", hist, [f"brief{j}-2", f"fact{j}"], "current"),
                    ("history_source", hist, [f"brief{j}-2"], "history"),
                ]:
                    res = call(
                        "/recall",
                        query=q,
                        limit=5,
                        embedding=vstr(v(q)),
                        state_mode=mode,
                    )
                    ranked = [decode.get(r["id"], "meta") for r in res["results"]]
                    r = results.setdefault(
                        kind,
                        {
                            "hits_at_1": 0,
                            "hits_at_5": 0,
                            "briefs": 0,
                            "slots": 0,
                            "ranks": [],
                        },
                    )
                    r["hits_at_1"] += int(bool(ranked and ranked[0] in gold))
                    r["hits_at_5"] += int(any(k in ranked for k in gold))
                    r["briefs"] += sum(m.startswith("brief") for m in ranked)
                    r["slots"] += len(ranked)
                    r["ranks"].append(
                        next((n + 1 for n, k in enumerate(ranked) if k in gold), None)
                    )
            return results

        step("decay", 390)
        return probe()


if __name__ == "__main__":
    dump(
        "retention",
        {
            k: arm(*opt)
            for k, opt in [
                ("current", (False, False, 0)),
                ("weight_only", (False, False, 0.2)),
                ("expiry", (True, False, 0)),
                ("split_only", (False, True, 0)),
                ("split_expiry", (True, True, 0)),
            ]
        },
    )
