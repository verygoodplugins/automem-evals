"""Prepare independent, blinded review of frozen fictional reader answers offline."""

import argparse
import json
from pathlib import Path

from .briefing import digest, require
from .briefing_reader import OUTCOMES, PEOPLE
from .historical.evaluate import human_forms
from .historical.sample import new_private_dir
from .judge_controls import pairs as judge_pairs


def comparisons(packets, answers, *, selective=False):
    """Keep earlier controls intact and freeze the selective comparisons separately."""
    if selective:
        candidate = "selective_expiry"
        probes = [
            (kind, baseline)
            for kind in ("now", "unique_detail", "history_source")
            for baseline in ("current", "generated_expiry", "transient_only")
        ]
    else:
        candidate = "generated_expiry"
        probes = [
            ("now", "current"),
            ("unique_detail", "current"),
            ("history_source", "current"),
            ("unique_detail", "split_expiry"),
        ]
    for i, person in enumerate(PEOPLE):
        for kind, baseline in probes:
            key = f"{kind}-{i}"
            expected = OUTCOMES[i] if kind == "now" else person
            ref = packets[baseline][key]
            row = {
                "group": str(i),
                "clock": "Static briefing fixture after all outcomes",
                "intent_before_call": f"{ref['mode']} / {ref['question']}",
                "review_only": {
                    "required_facts": [{"fact": expected, "span": expected}]
                },
            }
            for side, arm in (("A", baseline), ("B", candidate)):
                packet = packets[arm][key]
                require(
                    all(packet[k] == ref[k] for k in ("question", "mode")),
                    "mismatched reader questions",
                )
                text = answers[f"-{arm}-{key}"]
                row[side] = "\n".join(
                    [f"Reader answer — {text}", "Visible evidence", *packet["quotes"]]
                )
            yield row


def load_pairs(lab, *, selective=False):
    cache = lab / "reader-cache"
    packets, answers = {}, {}
    settings = []
    prefixes = ["", "generated-"]
    if selective:
        prefixes.append("selective-")
    for prefix in prefixes:
        inputs = json.loads((lab / f"{prefix}reader-inputs.json").read_text())
        outputs = json.loads((cache / f"{prefix}frozen.json").read_text())
        report = json.loads((cache / f"{prefix}report.json").read_text())
        require(
            not packets.keys() & inputs.keys() and not answers.keys() & outputs.keys(),
            "repeated experiment arm",
        )
        if prefix == "selective-":
            require(
                report["packets_digest"] == digest(inputs)
                and report["answers_digest"] == digest(outputs),
                "changed frozen answers or evidence",
            )
        packets.update(inputs)
        answers.update(outputs)
        settings.append((report["model_revision"], report["settings"]))
    require(all(s == settings[0] for s in settings), "reader model or settings changed")
    return list(comparisons(packets, answers, selective=selective))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--selective", action="store_true", help="review selective expiry only"
    )
    args = parser.parse_args()
    reader = load_pairs(args.lab, selective=args.selective)
    root = new_private_dir(args.output)
    forms = {"reader": reader}
    if not args.selective:
        forms["judge"] = list(judge_pairs())
    for name, pairs in forms.items():
        human_forms(pairs, root / name)
        form = root / name / "review.json"
        form.write_text(
            json.dumps(json.loads(form.read_text()), indent=2, ensure_ascii=False)
            + "\n"
        )
