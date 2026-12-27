"""Start one offline API on an ephemeral loopback port, for the controlled experiment launchers."""

import logging
import os
import sys
from pathlib import Path

# The parent supplies a fresh graph + collection and a minimal environment.
if __name__ == "__main__":
    if not os.environ["FALKORDB_GRAPH"].startswith("lab_"):
        raise ValueError("isolated graph required")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "automem"))
    # python-dotenv 1.0 predates PYTHON_DOTENV_DISABLED. Never load a sibling .env.
    import dotenv

    dotenv.load_dotenv = lambda *args, **kwargs: False
    import automem.enrichment.runtime_queue_bindings as bindings

    bindings._update_last_accessed_runtime = lambda **kwargs: None
    import app

    logging.disable(logging.INFO)
    from werkzeug.serving import make_server

    app.init_consolidation_scheduler = lambda: None
    app.init_sync_worker = lambda: None
    app.init_falkordb()
    app.init_qdrant()
    if os.environ["PROFILE"] == "semantic":
        # Test fixture only. Run AutoMem's native linker once the entire corpus is
        # present. No label, question, score or graph data enters the recall path.
        from flask import request, abort

        @app.app.post("/lab/semantic")
        def semantic_fixture():
            ids = request.get_json()["ids"]
            graph = app.get_memory_graph()
            if set(ids) != {
                row[0] for row in graph.query("MATCH (m:Memory) RETURN m.id").result_set
            }:
                abort(409)
            nominations = {
                (mid, other)
                for mid in ids
                for other, _ in app.link_semantic_neighbors(graph, mid)
            }
            actual = {
                tuple(row)
                for row in graph.query(
                    "MATCH (a:Memory)-[:SIMILAR_TO]->(b:Memory) RETURN a.id,b.id"
                ).result_set
            }
            if actual != nominations | {(b, a) for a, b in nominations}:
                abort(500)
            return {"edges": len(actual) // 2, "incident": len({a for a, _ in actual})}

    if os.environ["PROFILE"] not in ("cold", "semantic"):
        app.init_embedding_provider()
        app.init_embedding_pipeline()
        app.init_enrichment_pipeline()
    else:
        app.init_enrichment_pipeline = lambda: None
    with make_server("127.0.0.1", 0, app.app) as http:
        print("LAB_PORT", http.server_port, flush=True)
        http.serve_forever()
