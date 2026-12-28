"""Exercise three isolated 5k chains at once, outside any timing pass."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time
import uuid

RELEASE = Path("/srv/lab/release")
PROBE = RELEASE / "automem-evals/experiments/decay_batching"


def endpoint(compose, service, port):
    binding = sp.check_output([*compose, "port", service, str(port)], text=True).strip()
    host, _, value = binding.rpartition(":")
    if host != "127.0.0.1" or not 1 <= int(value) <= 65535:
        raise RuntimeError("Unexpected published address")
    return int(value)


def start(cleanup, prefix="capacity"):
    project = prefix + "-" + uuid.uuid4().hex
    print("Isolated Docker project", project, flush=True)
    compose = ["docker", "compose", "--env-file", "/dev/null", "-p", project,
               "-f", PROBE / "compose.yaml"]
    cleanup.callback(sp.check_call, [*compose, "down", "-v"])
    sp.check_call([*compose, "up", "-d", "--pull", "never"])
    graph = endpoint(compose, "graph", 6379)
    vector = endpoint(compose, "vectors", 6333)
    for _ in range(30):
        if (sp.call(["curl", "-fs", "--max-time", "2", f"http://127.0.0.1:{vector}/readyz"],
                    stdout=sp.DEVNULL) == 0 and
                sp.check_output([*compose, "exec", "-T", "graph", "redis-cli", "ping"],
                                text=True).strip() == "PONG"):
            return graph, vector
        time.sleep(1)
    raise RuntimeError("Stack unavailable")


def main(scratch):
    # Same read-only pin and synthetic grow() as the launcher.
    server = scratch / "server"
    server.mkdir()
    with tempfile_archive(scratch) as stream:
        sp.check_call(["tar", "-xf", "-", "-C", server], stdin=stream)
    shutil.copyfile(PROBE / "probe.py", scratch / "probe.py")
    sys.path.insert(0, str(scratch))
    import probe

    with ExitStack() as cleanup:
        ports = [start(cleanup) for _ in range(3)]
        probe.check(len({port for pair in ports for port in pair}) == 6, "Port collision")
        stacks = []
        name = "syntheticcapacity"
        for graph_port, vector_port in ports:
            graph = probe.FalkorDB(host="127.0.0.1", port=graph_port).select_graph(name)
            client = probe.QdrantClient(url=f"http://127.0.0.1:{vector_port}", timeout=30)
            cleanup.callback(client.close)
            graph.query("CREATE INDEX FOR (m:Memory) ON (m.id)")
            client.create_collection(name, vectors_config=probe.models.VectorParams(
                size=1024, distance=probe.models.Distance.COSINE))
            ids = []
            probe.grow(graph, client, name, ids, 5000,
                       datetime.now(timezone.utc) - timedelta(days=365))
            stacks.append((graph, client, ids[0]))
        time.sleep(5)
        for graph, client, first in stacks:
            count = graph.query("MATCH (m:Memory) RETURN count(m)").result_set[0][0]
            probe.check(count == client.count(name, exact=True).count == 5000, "Count changed")
            visible = client.retrieve(name, [row[2] for row in stacks], with_payload=False)
            probe.check([point.id for point in visible] == [first], "Unexpected cross-stack ID")
    (scratch / "capacity.json").write_text(json.dumps(
        {"stacks": len(stacks), "records_each": 5000, "loopback_ports": 6}))


def tempfile_archive(scratch):
    archive = scratch / "server.tar"
    sp.check_call(["git", "-C", RELEASE / "automem", "archive", "-o", archive, "HEAD",
                   "--", "automem", "consolidation.py"])
    return archive.open("rb")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
