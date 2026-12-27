"""Generate and score answers from temporary replay traces, without calling a judge."""

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from efficiency import additional_cases, spaced_sample
from holdout import CASES, UNRELATED
from local_reader import Reader, abstains, normalized, score
from metrics import paired
from policies import fixtures, locomo_adapter, public_cases
from reader_replay import ARMS, PAIRS

FACT_ANSWERS = (
    "7pm",
    "ferry",
    "fourteen days",
    "compostable",
    "Anya",
    "November",
    "silver key",
    "almonds",
    "atrium",
    "Marta",
    "early March",
    "six rides",
)
READERS = ("no_memory", *ARMS)
CONTRASTS = (("no_memory", "default"), *PAIRS)


def reference_cases(kind, path):
    """Align references by corpus and original position, including repeated question texts."""
    if kind == "locomo":
        facts = next(fixtures())
        labels = [
            v for _, a in zip(CASES, FACT_ANSWERS, strict=True) for v in (a, a, None)
        ]
        yield facts, labels + [None] * len(UNRELATED)
    if kind in ("locomo", "additional"):
        scopes = locomo_adapter.SAMPLES if kind == "locomo" else ("conv-41", "conv-42")
        cases = public_cases(path, None) if kind == "locomo" else additional_cases(path)
        data = json.loads(path.read_bytes())
        _, queries, _ = locomo_adapter.build(data, samples=scopes)
        for scope, case in zip(scopes, cases, strict=True):
            raw = next(s["qa"] for s in data if s["sample_id"] == scope)
            probes = [q for q in queries if q["scope"] == scope]
            if kind == "additional":
                probes = spaced_sample(probes, 24)
            labels = [raw[int(q["id"].rsplit("/q", 1)[1])]["answer"] for q in probes]
            yield case, labels
    elif kind == "longmem":
        data = json.loads(path.read_bytes())
        answers = {r["question"]: r["answer"] for r in data}
        if len(answers) != len(data):
            raise ValueError("ambiguous LongMemEval reference")
        for case in public_cases(None, path):
            question = case[5][0][1]
            yield case, [None if case[0] == "longmemeval_abs" else answers[question]]
    else:
        raise ValueError("unknown set")


def generate(reader, query, lists, docs):
    """Identical model inputs share one deterministic decode per question."""
    prompts = {}
    outputs = {}
    for arm, keys in {"no_memory": [], **lists}.items():
        evidence = tuple(docs[key] for key in keys)
        if evidence not in prompts:
            prompts[evidence] = reader.prompt(query, evidence)
        ids = prompts[evidence]
        if ids not in outputs:
            outputs[ids] = reader.generate(ids)
    return {
        arm: outputs[prompts[tuple(docs[key] for key in keys)]]
        for arm, keys in {"no_memory": [], **lists}.items()
    }, len(outputs)


def evaluate(reader, case, labels, trace):
    name, source, _, _, _, probes, limit = case
    docs = dict(trace["docs"])
    if any(
        k not in source or source[k].strip() != value.strip()
        for k, value in docs.items()
    ):
        raise ValueError("foreign or modified content")
    for item, (category, q, gold), label in zip(
        trace["questions"], probes, labels, strict=True
    ):
        if (
            item["dataset"] != name
            or item["query"] != q
            or bool(gold) != (label is not None)
        ):
            raise ValueError("reference mismatch")
        lists = item["lists"]
        if set(lists) != set(ARMS) or any(
            len(v) > limit or len(set(v)) != len(v) for v in lists.values()
        ):
            raise ValueError("incomplete or invalid arm")
        answers, count = generate(reader, q, lists, docs)
        row = dict(category=category, positive=bool(gold), decodes=count)
        for arm, answer in answers.items():
            success, f1 = score(answer, label)
            row[arm] = dict(
                correct=success,
                f1=f1,
                abstained=abstains(answer),
                empty=not answer.strip(),
                answer=normalized(answer),
                covered=bool(gold) and set(gold) <= set(lists.get(arm, [])),
            )
        yield row


def summary(rows):
    positives = [r for r in rows if r["positive"]]
    negatives = [r for r in rows if not r["positive"]]
    overall = {}
    for arm in READERS:
        overall[arm] = dict(
            correct=sum(r[arm]["correct"] for r in rows),
            exact=sum(r[arm]["correct"] for r in positives),
            f1=round(mean(r[arm]["f1"] for r in positives), 5) if positives else None,
            covered=sum(r[arm]["covered"] for r in positives),
            covered_exact=sum(
                r[arm]["covered"] and r[arm]["correct"] for r in positives
            ),
            false_abstentions=sum(r[arm]["abstained"] for r in positives),
            correct_abstentions=sum(r[arm]["abstained"] for r in negatives),
            unsupported=sum(
                not (r[arm]["abstained"] or r[arm]["empty"]) for r in negatives
            ),
            empty=sum(r[arm]["empty"] for r in rows),
        )
    comparisons = {}
    for a, b in CONTRASTS:
        results = paired(
            *[{i: r[k]["correct"] for i, r in enumerate(rows)} for k in (a, b)]
        )
        results["changed_answers"] = sum(r[a]["answer"] != r[b]["answer"] for r in rows)
        results["f1_delta"] = (
            round(mean(r[b]["f1"] - r[a]["f1"] for r in positives), 5)
            if positives
            else None
        )
        comparisons[f"{a} to {b}"] = results
    return dict(
        n=len(rows),
        positives=len(positives),
        negatives=len(negatives),
        decodes=sum(r["decodes"] for r in rows),
        overall=overall,
        paired=comparisons,
    )


def run(args):
    groups = defaultdict(list)
    reader = Reader(args.model, args.size)
    with gzip.open(args.trace, "rt") as lines:
        for i, (line, (case, labels)) in enumerate(
            zip(lines, reference_cases(args.kind, args.dataset), strict=True)
        ):
            groups[case[0]].extend(evaluate(reader, case, labels, json.loads(line)))
            print(i, case[0], len(groups[case[0]]), flush=True)
    return dict(
        reader="Xenova/flan-t5-" + args.size,
        revision=reader.revision,
        results={k: summary(rows) for k, rows in groups.items()},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("model", "dataset", "trace", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--kind", choices=("locomo", "additional", "longmem"), required=True
    )
    parser.add_argument("--size", choices=("small", "base"), required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args), indent=2) + "\n")
