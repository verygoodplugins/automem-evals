"""Can clustering copy already expired content into a new current record?

Run via run_briefing.sh --audit in the disposable product lab. This is a
deliberately concentrated failure case, separate from the primary trial.
"""

from briefing import require


def audit(expire):
    from audit import date, lab
    from live import link
    from replay import v, vstr

    marker = "Asterbridge"
    query = "Asterbridge inspection"
    with lab("cold") as (call, read, ids, add, step):
        for day in range(6):
            text = (
                f"Asterbridge inspection briefing. Request an obsolete gate inspection. Log {day}."
            )
            add(
                str(day),
                text,
                day,
                v(text),
                imp=0.8,
                extra={"t_invalid": date(day + 1)} if expire else {},
            )
        link(call, ids, [(str(i), str(i + 1), "RELATES_TO") for i in range(5)])
        read("MATCH (m:Memory) SET m.last_accessed = m.timestamp")
        result = step("decay", 30)
        require(result["processed"] == 6, "missing score")
        source_ids = set(ids.values())

        def visible(mode):
            response = call(
                "/recall",
                query=query,
                embedding=vstr(v(query)),
                limit=10,
                state_mode=mode,
                min_score=0,
            )
            rows = response["results"]
            return {
                "originals": sum(r["id"] in source_ids for r in rows),
                "copies_in_other_records": sum(
                    r["id"] not in source_ids and marker in r["memory"]["content"] for r in rows
                ),
            }

        before = visible("current")
        clustered = step("cluster", 30)
        summaries = read("MATCH (m:MetaMemory) RETURN m.content, m.t_invalid")
        edges = read("MATCH (:MetaMemory)-[r:SUMMARIZES]->(:Memory) RETURN count(r)")[0][0]
        require(
            clustered["meta_memories_created"] == len(summaries) == 1 and edges == 6,
            "cluster control missing",
        )
        return {
            "before": before,
            "after": visible("current"),
            "history": visible("history"),
            "summary_edges": edges,
            "copied_without_expiry": sum(
                marker in body and expiry is None for body, expiry in summaries
            ),
        }


def compare():
    control = audit(False)
    expired = audit(True)
    require(
        control["before"]["originals"] == 6 and expired["before"]["originals"] == 0,
        "invalid positive or negative control",
    )
    require(expired["history"]["originals"] == 6, "lost historical evidence")
    return {"unchanged": control, "expired": expired}
