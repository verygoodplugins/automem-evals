"""Report-only BEAM canary using the project's source-chat/rubric proxy."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from live import embedder, recall, write
from stack import stack, REVISION

# Keep runners/matrix from shadowing the controlled matrix module on later imports.
_runners = str(Path(__file__).resolve().parents[2] / "runners")
sys.path.insert(0, _runners)
try:
    import beam_retrieval_eval as beam
finally:
    sys.path.remove(_runners)

SHA = "c0519be25907005ba873c927c50877471d550873039d96c041554d0075a78ace"
CUTOFF = "2024-06-01T00:00:00+00:00"


def run(dataset, cache, count):
    import pyarrow.parquet as pq

    if hashlib.sha256(dataset.read_bytes()).hexdigest() != SHA:
        raise ValueError("unexpected BEAM revision")
    rows = pq.read_table(dataset)
    if not 1 <= count <= rows.num_rows:
        raise ValueError("invalid number of conversations")
    vector = embedder(cache)
    evaluations = []
    for i, r in enumerate(rows.slice(0, count).to_pylist()):
        conversation = beam.normalize_conversation(r, tier="100K", conversation_idx=i)
        chunks = beam.build_memory_chunks(conversation, run_id="controlled")
        docs = {chunk.key: chunk.content for chunk in chunks}
        if len(docs) != len(chunks) or len(conversation.questions) != 20:
            raise ValueError("incomplete conversation")
        with stack("cold", cache) as call:
            ids = write(call, vector, docs, dict.fromkeys(docs, CUTOFF), "beam")
            for question in conversation.questions:
                keys, _ = recall(
                    call, vector, question.question, ids, "beam", CUTOFF, 100
                )
                # The existing proxy extracts source IDs from the BEAM chunk prefixes.
                response = {
                    "results": [
                        {"id": ids[k], "memory": {"content": docs[k]}} for k in keys
                    ]
                }
                evaluations.append(beam.score_question(question, response))
    return dict(
        dataset_sha256=SHA,
        embedding_revision=REVISION,
        maturation="cold",
        scorer="beam_retrieval_eval.score_question",
        k=100,
        **beam.aggregate_results(evaluations)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--conversations", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(run(args.dataset, args.cache, args.conversations), indent=2) + "\n"
    )
