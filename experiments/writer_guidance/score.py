"""Audit the worker and compare evidence at an identical per-query reader allowance."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import replay


def score(packet, store, required, limit):
    visible = set()
    words = 0
    assert 0 < len(packet) <= 5 and 0 <= limit <= 100
    for row in packet:
        assert row and row[0] in store
        for key in row:
            if isinstance(key, int):
                # A shortened inline fragment costs words but conveys no full source.
                length = -key
            else:
                length = len(store[key]["content"].split())
            assert length > 0
            if words + length <= limit:
                words += length
                if isinstance(key, str):
                    visible.add(key)
    rank = next((i + 1 for i, r in enumerate(packet) if r[0] == required[0]), 6)
    return int(set(required) <= visible), words, rank


def verify(result):
    assert __debug__
    receipt, arms = result["receipt"], result["metrics"]
    assert receipt["state"] == "passed" and receipt["cleaned"] and not receipt["error"]
    assert receipt["sha"] == "8e825a9df23701c5cfdf587676b86afe43723c6d"
    f = replay.fixture()
    for field, raw in (
        ("script", replay.worker()),
        ("fixture", json.dumps(f, ensure_ascii=False) + "\n"),
    ):
        assert receipt[field + "_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert set(arms) == set(replay.ARMS)
    assert len({a["query_digest"] for a in arms.values()}) == 1
    for run in arms.values():
        assert run["model"] == "BAAI/bge-small-en-v1.5" and run["size"] == 384
        assert (
            run["counts"] == {"matched": 68}
            and len(run["packets"]) == len(f["probes"]) == 68
        )
        assert run["documents"] == 48 and run["edges"] == 36
    for suffix in ("", "_reverse"):
        names = ["current" + suffix, "guidance" + suffix]
        print(*names)
        totals = {}
        for i, (group, query, required) in enumerate(f["probes"]):
            pair = [(arms[name]["packets"][i], f["stores"][name]) for name in names]
            full = [score(packet, store, required, 100) for packet, store in pair]
            limit = min(v[1] for v in full)
            left, right = [
                score(packet, store, required, limit) for packet, store in pair
            ]
            assert max(left[1], right[1]) <= limit
            a, b = full
            if len(required) > 1:
                for name, (packet, store) in zip(names, pair, strict=True):
                    totals.setdefault("diagnostic " + name, Counter()).update(
                        n=1,
                        first_with_links=score(packet[:1], store, required, limit)[0],
                        top_only=score(
                            [[row[0]] for row in packet], store, required, limit
                        )[0],
                        support_in_top=int(required[1] in [row[0] for row in packet]),
                    )
            totals.setdefault(group, Counter()).update(
                n=1,
                before=left[0],
                after=right[0],
                gains=int(left[0] < right[0]),
                losses=int(left[0] > right[0]),
                packed_before=left[1],
                packed_after=right[1],
                full_before=a[0],
                full_after=b[0],
                words_before=a[1],
                words_after=b[1],
                top_before=int(a[2] == 1),
                top_after=int(b[2] == 1),
                up=int(a[2] > b[2]),
                down=int(a[2] < b[2]),
            )
            if left[0] != right[0] or a[2] != b[2] or a[0] != b[0]:
                print(query, limit, left, right, "full", a, b)
        for group, c in totals.items():
            print(group, dict(c))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    verify(json.loads(Path(sys.argv[1]).read_text()))
