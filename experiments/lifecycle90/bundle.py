"""Bundle a reviewed extension with the byte-pinned 90-day worker for automem-bench."""

import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PILOT_SHA = "d031787e366e492866fe9c8cee4ca0da0a009fe50ba5857c724744cbfbc1928b"


def build(extension, challenge=False, blind=False):
    raw = (HERE / "pilot.py").read_bytes()
    if hashlib.sha256(raw).hexdigest() != PILOT_SHA:
        raise ValueError("review pilot changes before updating the extension hooks")
    worker = raw.decode().split('if __name__ == "__main__":')[0]

    def insert(marker, body):
        nonlocal worker
        assert worker.count(marker) == 1
        worker = worker.replace(marker, body + marker)

    insert("    for day in DAYS:", "    study = Study(split)\n")
    insert(
        "            hits.append(measure(rows, required, forbidden))",
        "            study.observe(request, params, rows, day, project, kind, required, forbidden, documents, vectors, cosine, durations[-1])\n",
    )
    insert('        "vector_digest":', '        "study": study.report(),\n')
    code = (HERE / extension).read_text()
    if extension == "gateway_trial.py":
        code = (
            (HERE / "gateway.py").read_text().replace("from pilot import measure", "")
            + "\n"
            + code.replace(
                "from gateway import select, should_retry\nfrom pilot import measure",
                "",
            )
        )
    if challenge or blind:
        assert extension == "gateway_trial.py"
        code += "\n" + (HERE / "challenge.py").read_text().replace(
            "from pilot import history", ""
        )
    if blind:
        code += "\n" + (HERE / "blind.py").read_text().replace(
            "from challenge import events as challenge_events",
            "challenge_events = events",
        )
    return worker + "\n" + code + '\nARMS = ("inline",)\nmain()\n'


if __name__ == "__main__":
    import sys

    print(
        build(sys.argv[1], "--challenge" in sys.argv[2:], "--blind" in sys.argv[2:]),
        end="",
    )
