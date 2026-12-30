"""Extend the pinned one-file pilot with typed writes and exact edge audits."""

import ast
import sys
from pathlib import Path

import bundle

HERE = Path(__file__).parent


def inline(name):
    lines = (HERE / name).read_text().splitlines(keepends=True)
    for node in ast.parse("".join(lines)).body:
        if isinstance(node, ast.ImportFrom):
            assert node.module in {"gateway", "paths", "pilot", "blind"}
            lines[node.lineno - 1 : node.end_lineno] = [""] * (
                node.end_lineno - node.lineno + 1
            )
    return "".join(lines)


def build(fixture):
    assert fixture in {"projects", "challenge", "blind", "paths"}
    # Reuse the exact pilot and its existing fixture definitions.
    code = bundle.build(
        "gateway_trial.py", fixture == "challenge", fixture in ("blind", "paths")
    )
    start = code.index('"""Paired retrieval experiment.')
    end = (
        code.index('"""Fresh wording,')
        if fixture != "projects"
        else code.index('ARMS = ("inline",)')
    )
    code = (
        code[:start]
        + inline("paths.py")
        + "\n"
        + inline("path_trial.py")
        + "\n"
        + code[end:]
    )
    if fixture == "paths":
        marker = 'ARMS = ("inline",)'
        code = code.replace(
            marker,
            "previous_events = events\n" + inline("path_cases.py") + "\n" + marker,
        )
    edits = {
        "for a, b in links:": 'for a, b, *label in links:\n                relation = label[0] if label else "RELATES_TO"',
        '"type": "RELATES_TO",': '"type": relation,',
        "explicit.add((ids[a], ids[b]))": "explicit.add((ids[a], ids[b], relation))",
        "MATCH (a:Memory)-[:RELATES_TO]->(b:Memory) RETURN a.id,b.id": "MATCH (a:Memory)-[r]->(b:Memory) RETURN a.id,b.id,type(r)",
        "        native = {": """        assert pairs == explicit
        counts["hierarchy"] = sum(t == "PART_OF" for _, _, t in pairs)
        pairs = {(a,b) for a,b,_ in pairs}
        native = {""",
        "            explicit,": "            {(a,b) for a,b,_ in explicit},",
    }
    for old, new in edits.items():
        assert code.count(old) == 1, old
        code = code.replace(old, new)
    compile(code, "<lab>", "exec")
    return code


if __name__ == "__main__":
    print(build(sys.argv[1]), end="")
