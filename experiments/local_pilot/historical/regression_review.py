"""Offline evidence review of frozen regression packets. No calls to the candidate or a model."""

from collections import Counter
from datetime import timedelta

from ..briefing import require
from .evaluate import human_forms
from .field_report import read
from .observed import extract
from .sample import save, utc


def visible(packet):
    return "\n".join(part["text"] for part in packet["content"])


def evidence(packet, label, query):
    """Match both the source ID and a held-back span within its rendered preview."""
    parsed = extract(packet, query)
    target = label["target"]
    ranks = parsed["ids"][:5]
    hit = target in ranks
    matched = hit and label["span"] in parsed["spans"][ranks.index(target)]
    return {"first": ranks[:1] == [target], "top5": hit, "supported": matched}


def inspect(cases, packets, labels):
    groups = {r["index"]: r for r in labels}
    require(
        len(groups) == len(labels)
        and set(groups) == {i for i, c in enumerate(cases) if c["kind"] == "unbounded"},
        "missing references",
    )
    counts = {k: Counter() for k in ("question", "recent", "unbounded", "week")}
    forms = []
    for i, case in enumerate(cases):
        kind = case["kind"]
        if kind == "logged":
            continue
        args = case["args"]
        packet = packets[str(i)]
        entries = packet["structuredContent"]["results"]
        for entry in entries:
            stamp = utc(entry["created_at"])
            require(
                ("start" not in args or utc(args["start"]) <= stamp)
                and ("end" not in args or stamp <= utc(args["end"])),
                "date filter violated",
            )
        stat = counts[kind]
        stat.update(cases=1, empty=int(not entries), rows=len(entries))
        if kind in {"recent", "week"}:
            continue
        other = cases[i + 1]
        alt = packets[str(i + 1)]
        require(
            other["kind"] == {"question": "recent", "unbounded": "week"}[kind]
            and args["query"] == other["args"]["query"],
            "unpaired control",
        )
        pair = {
            "intent_before_call": args["query"],
            "clock": args.get("end", ""),
            "A": visible(packet),
            "B": visible(alt),
            "review_only": {"required_facts": []},
        }
        forms.append(pair)
        if kind == "question":
            for key, body in [("question", packet), ("recent", alt)]:
                counts[key]["reader_quote"] += bool(extract(body, args["query"])["reader"]["quote"])
            continue
        ref = groups[i]
        start, end = utc(other["args"]["start"]), utc(other["args"]["end"])
        day = utc(ref["day"] + "T00:00:00+00:00")
        require(
            end - start == timedelta(days=7, microseconds=-1)
            and (day - start) in (timedelta(days=1), timedelta(days=5))
            and ref["span"]
            and ref["span"] not in args["query"]
            and ref["target"] not in args["query"],
            "invalid date control",
        )
        pair["clock"] = end.isoformat()
        pair["review_only"]["required_facts"] = [
            {"fact": "Evidence from the requested briefing on " + ref["day"], "span": ref["span"]}
        ]
        a, b = [evidence(body, ref, args["query"]) for body in (packet, alt)]
        stat.update(a)
        counts["week"].update(b)
        counts["week"]["gained"] += b["supported"] and not a["supported"]
        counts["week"]["lost"] += a["supported"] and not b["supported"]
    return counts, forms


def review(out, matched):
    cases = read(out / "requests.json")
    labels = read(out / "labels.json")
    results = {}
    for arm in ("base",) if matched else ("base", "candidate"):
        results[arm], forms = inspect(cases, read(out / arm / "packets.json"), labels)
        human_forms(forms, out / arm / "blinded")
    save(out / "evidence.json", results)
