"""Replay frozen type predictions and associations. No provider, prompt or gold answers."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from worker import CLASSIFIER

TYPES = {"Decision", "Pattern", "Preference", "Style", "Habit", "Insight", "Context"}
LINKS = {
    "LEADS_TO",
    "REINFORCES",
    "CONTRADICTS",
    "DERIVED_FROM",
    "PART_OF",
    "EXEMPLIFIES",
    "PREFERS_OVER",
    "RELATES_TO",
}


def alternatives(days, capture):
    """Filter without new inference and permute *both* endpoints within each day."""
    by_day = defaultdict(list)
    for i, day in enumerate(days):
        by_day[day].append(i)
    rotate = {
        index: items[(j + len(items) // 2) % len(items)]
        for items in by_day.values()
        for j, index in enumerate(items)
    }
    out = {}
    for model in ("luna", "sol"):
        links, strong, seen = [], [], set()
        for a, b, label, confidence in capture[model]:
            assert type(a) is type(b) is int and a in rotate and b in rotate and a != b
            pair = tuple(sorted((a, b)))
            assert pair not in seen and label in LINKS and confidence in {"strong", "supported"}
            seen.add(pair)
            links.append([a, b, label])
            if confidence == "strong" and days[a] != days[b]:
                strong.append([a, b, label])
        out[model] = links
        out[model + "_cross"] = strong
    out["control"] = [[rotate[a], rotate[b], label] for a, b, label in out["sol"]]
    return out


def attach(fixture, topic):
    """Replace all annotated links. Preserve the same validity dates and reflections."""
    path = Path(__file__).with_name("replay") / (topic + ".json")
    capture = json.loads(path.read_bytes())
    original = json.dumps(fixture, ensure_ascii=False).encode()
    assert hashlib.sha256(original).hexdigest() == capture["signals_sha256"]
    assert fixture["sweep"] == "signals" and capture["classifier"] == CLASSIFIER
    fixture.update(classifier=CLASSIFIER, sweep="writers")
    for group, source in zip(fixture["groups"], capture["histories"], strict=True):
        del group["edges"], group["tracked"]
        days = [stamp[:10] for stamp, _ in group["turns"]]
        group["writers"] = alternatives(days, source)
        classes = source["classes"]
        insights = dict(group["insights"])
        assert len(classes) == len(days)
        for i, (kind, score, origin) in enumerate(classes):
            assert kind in TYPES and type(score) in {int, float} and 0 <= score <= 1
            if i in insights:
                assert (kind, score, origin) == ("Insight", insights[i], "reflection")
            else:
                assert origin in {"rules", "luna"}
        group["classes"] = classes
    assert (
        hashlib.sha256(json.dumps(fixture, ensure_ascii=False).encode()).hexdigest()
        == capture["fixture_sha256"]
    )
