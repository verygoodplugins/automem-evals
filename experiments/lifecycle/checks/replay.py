"""Small hand-built paired BGE diagnostic. Current and historical uses of daily briefings."""

from audit import lab, date, dump, cache, vstr, mature, datetime, timezone, start
from live import embedder
from collections import Counter

v = embedder(cache)
# Each project has one durable outcome, older transient tasks, and one fact that only the logs name.
topics = [
    (
        "John's car insurance",
        "John signed a policy with North Bay Mutual for his new car.",
        "ask for quotes",
        "the agent was Nell",
        "Which insurer covers John's new car?",
        "Who was the agent for John's car insurance?",
    ),
    (
        "Orion telescope mount",
        "Orion now runs on an Atlas equatorial mount.",
        "check mount vendors",
        "the tester was Finn",
        "Which mount is installed on the Orion telescope?",
        "Who tested the Orion telescope mount?",
    ),
    (
        "Saffron greenhouse irrigation",
        "Saffron now waters its greenhouse via a drip line.",
        "compare watering systems",
        "the designer was Mia",
        "How is the Saffron greenhouse watered?",
        "Who designed the Saffron greenhouse irrigation?",
    ),
    (
        "Delta office badges",
        "The Delta office uses NFC credentials for building entry.",
        "review badge readers",
        "the installer was Ali",
        "What entry technology does the Delta office use?",
        "Who installed the Delta office badges?",
    ),
    (
        "Helix art co-op venue",
        "Helix art co-op booked Cedar Hall for its show.",
        "tour venues",
        "the scout was Ren",
        "Which venue did the Helix art co-op book?",
        "Who scouted the Helix art co-op venue?",
    ),
]
earlier = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def run(expire):
    with lab("enriched") as (call, read, ids, add, step):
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
        mature(call, "enriched", date(7))
        decode = {val: key for key, val in ids.items()}

        def probe():
            results = {}
            for j, (name, answer, todo, detail, now, hist) in enumerate(topics):
                for kind, q, gold, mode in [
                    ("now", now, f"answer{j}", "current"),
                    ("only_in_logs", hist, f"brief{j}-2", "current"),
                    ("history", hist, f"brief{j}-2", "history"),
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
                    r["hits_at_1"] += int(ranked[:1] == [gold])
                    r["hits_at_5"] += int(gold in ranked)
                    r["briefs"] += sum(m.startswith("brief") for m in ranked)
                    r["slots"] += len(ranked)
                    r["ranks"].append(
                        ranked.index(gold) + 1 if gold in ranked else None
                    )
            return results

        output = {"enriched": probe()}

        def project(key):
            return key[5] if key.startswith("brief") else key[-1]

        def edges():
            pairs = read(
                "MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r),r.kind"
            )
            return dict(
                Counter(
                    f"{edge}/{kind or '-'}/"
                    + (
                        "same"
                        if project(decode[a]) == project(decode[b])
                        else "different"
                    )
                    for a, b, edge, kind in pairs
                )
            )

        output["initial_relations"] = edges()
        step("decay", 7)
        output["eligible_day7"] = read(
            "MATCH (m:Memory) WHERE m.relevance_score > 0.3 RETURN count(m)"
        )[0][0]
        step("creative", 7)
        output["relations_after_dream"] = edges()
        c = step("cluster", 7)
        output["cluster_day7"] = dict(
            count=c["clusters_found"],
            created=c["meta_memories_created"],
            samples=[
                sorted(decode[mid] for mid in x["memory_ids"])
                for x in c["sample_clusters"]
            ],
        )
        step("decay", 390)
        output["eligible_day390"] = read(
            "MATCH (m:Memory) WHERE m.relevance_score > 0.3 RETURN count(m)"
        )[0][0]
        output["after_jobs"] = probe()
        dump("expiry" if expire else "no_expiry", output)


if __name__ == "__main__":
    run(False)
    run(True)
