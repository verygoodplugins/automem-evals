"""Question-conditioned excerpt selection on the original ten ranked histories."""

import hashlib
import json
import math
import os
import time
from pathlib import Path

REVISION = "a598b410e328c4988baaf0e8425a5f1eeb71b755"
MODEL = "BAAI/bge-small-en-v1.5"
# Equal-size synthetic banks for an optional conservative query-only policy.
COMBINE = [
    "How much time passed between starting the course and finishing my exams?",
    "Which happened first, the concert or the visit to the museum?",
    "What was the order of the places we went to on our trips?",
    "How many different projects have I mentioned working on in total?",
    "What is the total amount I spent across all the purchases?",
    "List all the sports I said I had tried over the years.",
    "How did my commute change from my old job to my current one?",
    "Which of my appointments happened after the holidays?",
]
DIRECT = [
    "What is the name of the course I enrolled in?",
    "When did I tell you about the concert?",
    "Where did we go on our last trip?",
    "Which project did I say I was working on?",
    "How much did I pay for my new jacket?",
    "What sport do I like best?",
    "How long is my current commute?",
    "What advice did you give me about making an appointment?",
]


def passages(sessions):
    for j, session in enumerate(sessions[1:], 1):
        for i, (assistant, reply) in enumerate(session):
            if assistant and len(reply) > 12:
                prompt = session[i - 1][1] if i and session[i - 1][0] == 0 else ""
                yield j, i, prompt[:600] + "\n" + reply[:240]


def render(sessions, positions):
    keep = {tuple(p) for p in positions}
    assert len(keep) == len(positions) == min(3, sum(1 for _ in passages(sessions)))
    assert keep <= {(j, i) for j, i, _ in passages(sessions)}
    result = []
    for j, session in enumerate(sessions):
        turns = []
        for i, (assistant, text) in enumerate(session):
            if assistant and j and len(text) > 12 and (j, i) not in keep:
                text = "[…]"
            turns.append(("Assistant: " if assistant else "User: ") + text)
        result.append("\n".join(turns))
    return result


def run(cases):
    assert __debug__ and os.environ["AUTOMEM_REVISION"] == REVISION
    assert not os.getenv("OPENAI_API_KEY") and 0 < len(cases) <= 80
    from automem.embedding.fastembed import FastEmbedProvider
    import numpy as np

    p = FastEmbedProvider(model_name=MODEL, dimension=384)
    assert p.model_name == MODEL and p.dimension() == 384
    digest = hashlib.sha256()

    def embed(texts):
        v = np.asarray(p.generate_embeddings_batch(texts), dtype="<f4")
        assert v.shape == (len(texts), 384) and np.isfinite(v).all()
        lengths = np.linalg.norm(v, axis=1, keepdims=True)
        assert np.all(lengths > 0)
        digest.update(v.tobytes())
        return v / lengths

    def support(scores):
        return float(np.mean(np.sort(scores)[-2:]))

    prototypes = embed(COMBINE + DIRECT)
    rows = []
    total = 0
    for n, (question, sessions) in enumerate(cases):
        assert len(sessions) == 10 and question and all(sessions)
        start = time.perf_counter()
        candidates = sorted(passages(sessions), key=lambda p: len(p[2]))
        assert candidates
        q = embed([question])[0]
        scores = prototypes @ q
        delta = support(scores[: len(COMBINE)]) - support(scores[len(COMBINE) :])
        ranked = []
        for k in range(0, len(candidates), 16):
            batch = candidates[k : k + 16]
            similarities = embed([text for j, i, text in batch]) @ q
            ranked.extend(
                (-float(score), j, i)
                for score, (j, i, _) in zip(similarities, batch, strict=True)
            )
        total += len(candidates)
        selected = [[j, i] for score, j, i in sorted(ranked)[:3]]
        output = render(sessions, selected)
        assert len(output) == 10
        rows.append(
            [selected, round(delta, 6), round(1000 * (time.perf_counter() - start), 3)]
        )
        if n % 10 == 0:
            print("PROGRESS selected", n + 1, "of", len(cases), flush=True)
    return dict(
        model=p.model_name,
        queries=len(rows),
        passages=total,
        anchors=len(prototypes),
        digest=digest.hexdigest(),
        runs=rows,
        fallback_embeddings=0,
    )


if __name__ == "__main__":
    result = json.dumps(
        run(json.loads(Path("/fixture.json").read_bytes())), separators=(",", ":")
    )
    assert len(result) < 261000
    print("RESULT " + result)
