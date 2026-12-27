"""Lossless import of the two artifacts. Never rebase access times or repair drift."""

import gzip
import json
import re
import tarfile
from collections import Counter, defaultdict
from hashlib import sha256


def digest(item):
    return sha256(
        json.dumps(
            item, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def read_archive(path):
    data = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            role = member.name.split("/")[0]
            if (
                role not in {"falkordb", "qdrant"}
                or not member.isfile()
                or role in data
            ):
                raise ValueError("unexpected archive member")
            with gzip.GzipFile(fileobj=archive.extractfile(member)) as stream:
                data[role] = json.load(stream)
    g, v = data["falkordb"], data["qdrant"]
    if (
        g["timestamp"] != v["timestamp"]
        or len(g["nodes"]) != g["stats"]["node_count"]
        or len(g["relationships"]) != g["stats"]["relationship_count"]
        or len(v["points"]) != v["stats"]["points_count"]
    ):
        raise ValueError("unpaired or incomplete backup")
    return g, v


def inspect(g, v):
    nodes, edges, points = g["nodes"], g["relationships"], v["points"]
    ids = {n["id"]: n["properties"]["id"] for n in nodes}
    if (
        len(ids) != len(nodes)
        or len(set(ids.values())) != len(nodes)
        or not all(ids.values())
    ):
        raise ValueError("missing or duplicate node identifiers")
    graph = {
        n["properties"]["id"]: n["properties"] for n in nodes if "Memory" in n["labels"]
    }
    vector = {p["id"]: p["payload"] for p in points}
    if len(vector) != len(points):
        raise ValueError("duplicate vector identifiers")
    common = graph.keys() & vector.keys()
    return {
        "nodes": len(nodes),
        "memories": len(graph),
        "edges": len(edges),
        "points": len(vector),
        "dimension": v["stats"]["vector_size"],
        "graph_only": len(graph.keys() - vector.keys()),
        "vector_only": len(vector.keys() - graph.keys()),
        "dangling": sum(
            e["source_id"] not in ids or e["target_id"] not in ids for e in edges
        ),
        "unequal": {
            field: sum(graph[i].get(field) != vector[i].get(field) for i in common)
            for field in (
                "tags",
                "scope",
                "t_valid",
                "t_invalid",
                "content",
                "relevance_score",
            )
        },
    }


def identifier(word):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", word):
        raise ValueError("unexpected Cypher identifier")
    return word


def chunks(rows, n=256):
    for start in range(0, len(rows), n):
        yield rows[start : start + n]


def restore(graph, client, g, v):
    from qdrant_client.models import Distance, PointStruct, VectorParams

    labels = defaultdict(list)
    refs = {}
    for node in g["nodes"]:
        key = tuple(map(identifier, node["labels"]))
        labels[key].append(node["properties"])
        refs[node["id"]] = (key[0], node["properties"]["id"])
    for label in sorted({k[0] for k in labels}):
        graph.query(f"CREATE INDEX FOR (n:{label}) ON (n.id)")
    for names, items in labels.items():
        for batch in chunks(items):
            res = graph.query(
                f"UNWIND $rows AS row CREATE (n:{':'.join(names)}) SET n += row",
                {"rows": batch},
            )
            if res.nodes_created != len(batch):
                raise ValueError("incomplete node restore")
    by_type = defaultdict(list)
    for edge in g["relationships"]:
        sl, src = refs[edge["source_id"]]
        tl, dst = refs[edge["target_id"]]
        by_type[(sl, identifier(edge["type"]), tl)].append(
            {"a": src, "b": dst, "p": edge["properties"]}
        )
    for (sl, kind, tl), items in by_type.items():
        for batch in chunks(items):
            res = graph.query(
                f"UNWIND $rows AS row MATCH (a:{sl} {{id: row.a}}) MATCH (b:{tl} {{id: row.b}}) "
                f"CREATE (a)-[r:{kind}]->(b) SET r += row.p",
                {"rows": batch},
            )
            if res.relationships_created != len(batch):
                raise ValueError("incomplete edge restore")
    client.create_collection(
        "memories",
        vectors_config=VectorParams(
            size=v["stats"]["vector_size"],
            distance=Distance.COSINE,
        ),
    )
    for batch in chunks(v["points"], 128):
        client.upsert("memories", points=[PointStruct(**p) for p in batch], wait=True)


def fingerprint(graph, client, g, v):
    """Compare every property, directed edge (including multiplicity), payload and coordinate."""
    expected = {
        n["properties"]["id"]: (sorted(n["labels"]), n["properties"])
        for n in g["nodes"]
    }
    actual = {}
    for page in chunks(g["nodes"], 1000):
        ids = [row["properties"]["id"] for row in page]
        for labels, props in graph.query(
            "MATCH (n) WHERE n.id IN $ids RETURN labels(n),properties(n)", {"ids": ids}
        ).result_set:
            actual[props["id"]] = sorted(labels), props
    (count,) = graph.query("MATCH (n) RETURN count(n)").result_set[0]
    refs = {n["id"]: n["properties"]["id"] for n in g["nodes"]}
    target_edges = Counter(
        digest([refs[e["source_id"]], e["type"], refs[e["target_id"]], e["properties"]])
        for e in g["relationships"]
    )
    edges = Counter()
    (edge_count,) = graph.query("MATCH ()-[r]->() RETURN count(r)").result_set[0]
    for start in range(0, edge_count, 2000):
        block = graph.query(
            f"MATCH (a)-[r]->(b) WHERE id(r) >= {start} AND id(r) < {start + 2000} "
            "RETURN a.id,type(r),b.id,properties(r)"
        ).result_set
        edges.update(digest(row) for row in block)
    points = {p["id"]: p for p in v["points"]}
    saved, offset, delta, bad_payloads = {}, None, 0.0, 0
    while True:
        page, offset = client.scroll(
            "memories", limit=256, offset=offset, with_payload=True, with_vectors=True
        )
        for p in page:
            original = points[p.id]
            saved[p.id] = digest([p.payload, p.vector])
            delta = max(
                delta,
                max(
                    abs(x - y)
                    for x, y in zip(original["vector"], p.vector, strict=True)
                ),
            )
            bad_payloads += p.payload != original["payload"]
        if offset is None:
            break
    drift = {
        "node_count_delta": count - len(expected),
        "node_mismatches": sum(actual.get(k) != val for k, val in expected.items()),
        "missing_edges": sum((target_edges - edges).values()),
        "extra_edges": sum((edges - target_edges).values()),
        "edge_count_delta": edge_count - len(g["relationships"]),
        "vector_ids_changed": len(saved.keys() ^ points.keys()),
        "payload_mismatches": bad_payloads,
        "max_coordinate_error": delta,
    }
    if delta > 1e-6 or any(v for k, v in drift.items() if k != "max_coordinate_error"):
        raise FidelityError(drift)
    return digest([actual, edges, saved]), drift


class FidelityError(ValueError):
    """Aggregate drift only."""
