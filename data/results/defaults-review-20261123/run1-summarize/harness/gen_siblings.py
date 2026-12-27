"""Phase 2 (hard) add-on: one long same-project, same-domain sibling per gold memory.

Siblings share the project name, topic label, context pool and decoy style of their
gold memory but carry no gold sentence, so a paraphrase query can only rank the gold
memory first if the stored text still carries the specific fact. Deterministic.
Usage: gen_siblings.py FIXTURE_V1 OUT_SIBLINGS
"""
import hashlib
import json
import random
import sys

import gen_fixture as g

SEED2 = 20261124


def main():
    v1 = json.load(open(sys.argv[1]))
    g.rng = random.Random(SEED2)
    sibs = []
    for doc in v1["documents"]:
        if doc["kind"] != "gold":
            continue
        text = g.body(doc["project"], doc["domain"], None, "middle")
        while len(text) < 600:
            text += " " + g.rng.choice(g.DOMAINS[doc["domain"]][4])
        assert 500 < len(text) <= 2000
        assert doc["identifier"] not in text
        sibs.append({"id": "sib-" + doc["id"][5:], "kind": "sibling", "project": doc["project"],
                     "domain": doc["domain"], "content": text})
    blob = json.dumps(sibs, sort_keys=True, ensure_ascii=False)
    out = {"seed": SEED2, "v1_fixture_sha256": v1["fixture_sha256"],
           "fixture_sha256": hashlib.sha256(blob.encode()).hexdigest(), "documents": sibs, "queries": v1["queries"]}
    json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    print(len(sibs), out["fixture_sha256"])


if __name__ == "__main__":
    main()
