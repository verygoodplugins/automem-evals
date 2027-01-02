"""Build the separate query routing timing control from the exact selector."""

from pathlib import Path


def timing_worker():
    source = Path(__file__).with_name("selector.py").read_text()
    prefix = source[: source.index("    total = 0")].replace(
        "0 < len(cases) <= 80", "len(cases) == 500"
    )
    suffix = source[source.index('if __name__ == "__main__":') :]
    return (
        prefix
        + """    for question in cases:
        assert isinstance(question,str) and question
        start = time.perf_counter()
        q = embed([question])[0]
        scores = prototypes @ q
        delta = support(scores[:len(COMBINE)]) - support(scores[len(COMBINE):])
        rows.append([round(delta,6), round(1000*(time.perf_counter()-start),3)])
    return dict(model=p.model_name,queries=len(rows),anchors=len(prototypes),runs=rows,
                fallback_embeddings=0,digest=digest.hexdigest())


"""
        + suffix
    )


if __name__ == "__main__":
    print(timing_worker(), end="")
