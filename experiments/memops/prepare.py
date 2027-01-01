"""Build a text-only MemOps fixture and a separate, local answer key. Python 3.10+."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from types import ModuleType

UPSTREAM = "312af65e2c7b6d1b70f062ffa8b4cde32aaf6f35"
SCAFFOLD = "f5e88209a327676ced1ce2547ebbee44800a9baa"
ADAPTER = "82401680b1adf1e219e2102e29e92c90be990440c4eab49b352fb599eaa9ffc1"


def adapter():
    # The reviewed #109 scaffold lives on a retained branch, outside main.
    code = subprocess.check_output(
        ["git", "show", SCAFFOLD + ":runners/memops/adapter.py"], cwd=Path(__file__).parent
    )
    if hashlib.sha256(code).hexdigest() != ADAPTER:
        raise ValueError("unexpected adapter")
    module = ModuleType("memops_adapter")
    exec(compile(code, "adapter.py", "exec"), module.__dict__)  # noqa: S102 - verified SHA-256 above
    return module


def load(upstream, topic, long, arm="raw"):
    a = adapter()
    a.verify_pin(upstream)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=upstream)

    if (
        git("rev-parse", UPSTREAM + ":generated_result").strip()
        != b"afd79cb5770c2ab76196c02e115718995b07fdac"
    ):
        raise ValueError("unexpected dataset")
    setting = a.SETTINGS[int(long)]
    result, key = [], []
    names = sorted((upstream / a.UPSTREAM["evidence_dir"]).glob(topic + "_*.json"))
    for index, name in enumerate(names):
        record = json.loads(name.read_bytes())
        injected = None
        if long:
            injected = json.loads(
                git(
                    "show",
                    UPSTREAM + ":generated_result/4-inject_evidence_with_distractors/" + name.name,
                )
            )
        scope = {"run_tag": "pilot", "record_id": f"r{index}", "setting": setting}
        raw = a.ingest_plan(record, arm="raw_turns", injected=injected, **scope)
        docs = sorted(raw["steps"], key=lambda x: x["body"]["timestamp"])
        refs = {step["ref"]: i for i, step in enumerate(docs)}
        assert len(refs) == len(docs) and not raw["warnings"]
        # Uniform input tags. Neither evidence nor background turns reveal their role.
        tags = ["memops:pilot", f"memops:conv:r{index}"]
        items = [[s["body"]["timestamp"], s["body"]["content"]] for s in docs]
        queries = a.recall_plan(record, **scope)
        questions = {
            q["question_pair_id"]: q for q in record["answer"] if q["evaluation_setting"] == setting
        }
        assert len(questions) == len(queries)
        for q in queries:
            target = questions[q["question_pair_id"]]
            support = set()
            for span in target["gold_provenance"]:
                row = refs["c{}t{}".format(span["segment_index"], span["turn_index"])]
                assert span["quote"].casefold() in items[row][1].casefold()
                support.add(row)
            assert support and q["params"]["tags"] == tags
            key.append(
                {
                    "group": index,
                    "task": record["operation_type"],
                    "probe": q["probe"],
                    "pair": q["question_pair_id"],
                    "gold": sorted(support),
                    "labels": q["labels"],
                }
            )
        group = {"turns": items, "tags": tags, "queries": [q["params"] for q in queries]}
        if arm != "raw":
            # Use annotations only to control the writer. Both arms have identical inputs
            # and validity intervals. No operation, target or evidence tags enter recall.
            plan = a.ingest_plan(record, arm="oracle_lifecycle_soft", injected=injected, **scope)
            assert not plan["warnings"]
            changes, edges, insights, tracked = [], [], [], set()
            for step in plan["steps"]:
                if step["step"] == "store" and step["body"]["type"] == "Insight":
                    b = step["body"]
                    refs[step["ref"]] = len(items)
                    insights.append([len(items), b["confidence"]])
                    items.append([b["timestamp"], b["content"]])
                elif step["step"] == "patch":
                    changes.append([refs[step["ref"]], step["body"]["t_invalid"]])
                elif step["step"] == "associate":
                    pair = [refs[step["from"]], refs[step["to"]]]
                    tracked.update(pair)
                    if arm == "linked":
                        edges.append([*pair, step["type"]])
            group.update(invalid=changes, edges=edges, insights=insights, tracked=sorted(tracked))
        result.append(group)
    assert len(result) == 5 and len(key) == 25
    return result, key


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("upstream", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--arm", default="raw", choices=["raw", "state", "linked"])
    p.add_argument("--topic", default="A02", choices=["A02", "B01", "C10", "D05"])
    p.add_argument("--long", action="store_true")
    p.add_argument("--sweep", action="store_true")
    p.add_argument("--proposed", action="store_true", help="Repeat the 0.25 proposal against zero")
    p.add_argument(
        "--signals", action="store_true", help="Isolate links and prior access on long histories"
    )
    p.add_argument(
        "--writers", action="store_true", help="Replay agent links and Luna classifications"
    )
    args = p.parse_args()
    if args.writers:
        if args.signals:
            p.error("choose either --writers or --signals")
        args.signals = True
    if args.signals:
        if args.arm != "raw" or args.proposed or args.sweep or not args.long:
            p.error("--signals requires --long and chooses its own arm and weights")
        args.arm = "linked"

    if not __debug__:
        p.error("assertions are required for fixture validation")
    if not args.long and args.topic != "A02":
        p.error("the short control uses A02")
    if args.proposed and (args.sweep or not args.long or args.arm != "raw"):
        p.error("--proposed is a separate sweep for long raw histories")
    if args.arm != "raw" and not args.signals and not (args.long and args.topic == "A02"):
        p.error("state and linked controls use longitudinal A02")
    rows, key = load(args.upstream, args.topic, args.long, args.arm)
    total = sum(len(r["turns"]) for r in rows)
    if args.signals:
        assert all(
            next(q for q in key if q["group"] == i)["probe"] == "OperationTrace"
            for i in range(len(rows))
        )
    extra = (2 if args.topic == "A02" else 1) if args.arm != "raw" else 0
    assert total == extra + (
        {"A02": 1328, "B01": 1353, "C10": 1353, "D05": 1393}[args.topic] if args.long else 60
    )
    fixture = {
        "groups": rows,
        "days": 50 if args.long else 3,
        "sweep": "signals" if args.signals else "proposed" if args.proposed else args.sweep,
    }
    if args.writers:
        from writers import attach

        attach(fixture, args.topic)
    raw = json.dumps(fixture, ensure_ascii=False).encode()
    args.out.with_suffix(".json").write_bytes(raw)
    bound = {"fixture_sha256": hashlib.sha256(raw).hexdigest(), "questions": key}
    args.out.with_suffix(".key.json").write_text(json.dumps(bound, ensure_ascii=False))
    print(
        "records",
        len(rows),
        "writes",
        total,
        "questions",
        len(key),
        "provenance",
        sum(len(q["gold"]) for q in key),
    )
