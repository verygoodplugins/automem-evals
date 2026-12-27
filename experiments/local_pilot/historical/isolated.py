"""Private lab stores. No host mounts or published Docker ports. Scope cleanup by random project."""

import json
import os
import secrets
import socketserver
import subprocess
import threading
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

COMPOSE = Path(__file__).with_name("compose.yaml")


@contextmanager
def bridge(container, port):
    # Docker's network=none still has a private loopback. Stream the local client's
    # bytes to it over Docker's stdio, without putting the stores on any network.
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            program = f"exec 3<>/dev/tcp/127.0.0.1/{port}; cat <&3 & cat >&3; kill $!"
            subprocess.run(
                ["docker", "exec", "-i", container, "bash", "-ec", program],
                stdin=self.request,
                stdout=self.request,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler) as server:
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


def docker(*args):
    return subprocess.check_output(
        ["docker", *args], stderr=subprocess.DEVNULL, text=True
    ).strip()


@contextmanager
def fresh():
    project = "hist_" + secrets.token_hex(12)
    if os.getenv("DOCKER_HOST") or not docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
    ).startswith("unix://"):
        raise ValueError("use a local Docker socket")
    if docker("ps", "-aq", "--filter", "label=com.docker.compose.project=" + project):
        raise RuntimeError("project collision")
    compose = ("compose", "--env-file", os.devnull, "-f", str(COMPOSE), "-p", project)
    try:
        docker(*compose, "up", "-d", "--pull", "never")
        with ExitStack() as stack:
            ports, images = [], {}
            for service, number in (("graph", 6379), ("vectors", 6333)):
                cid = docker(*compose, "ps", "-q", service)
                (meta,) = json.loads(docker("inspect", cid))
                config = meta["HostConfig"]
                if (
                    config["NetworkMode"] != "none"
                    or config.get("PortBindings")
                    or config["LogConfig"]["Type"] != "none"
                    or any(m["Type"] != "volume" for m in meta["Mounts"])
                ):
                    raise RuntimeError("container isolation check failed")
                images[service] = meta["Image"]
                ports.append(stack.enter_context(bridge(cid, number)))
            yield (*ports, images)
    finally:
        docker(*compose, "down", "-v", "--timeout", "2")
        label = "label=com.docker.compose.project=" + project
        if docker("ps", "-aq", "--filter", label) or docker(
            "volume", "ls", "-q", "--filter", label
        ):
            raise RuntimeError("failed to remove disposable project")


def connect(ports, *, reuse=False):
    import httpx
    from falkordb import FalkorDB
    from qdrant_client import QdrantClient

    graph_port, vector_port, _ = ports
    for _ in range(10):
        try:
            db = FalkorDB(host="127.0.0.1", port=graph_port, socket_timeout=60)
            graph = db.select_graph("memories")
            count = graph.query("MATCH (n) RETURN count(n)").result_set[0][0]
            options = {}
            if reuse:
                options["limits"] = httpx.Limits(max_connections=1, max_keepalive_connections=1)
            client = QdrantClient(
                host="127.0.0.1", port=vector_port, timeout=60, trust_env=False, **options
            )
            collections = client.get_collections().collections
            break
        except Exception:  # noqa: BLE001 - transient DB client startup errors
            time.sleep(1)
    else:
        raise RuntimeError("disposable databases unavailable")
    if count or collections:
        raise ValueError("expected completely empty lab stores")
    return graph, client
