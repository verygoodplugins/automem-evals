"""Run INSIDE the API container (python - < this file, JSON on a mounted path).

Full-pool vector cosine for every gold memory, independent of /recall limits:
embeds each probe query with the server's own FastEmbedProvider (bge-base 768d)
and asks Qdrant for the score of each gold point id. Reads /tmp/fp_in.json
([{"key":..., "query":..., "ids":[...]}]) and writes /tmp/fp_out.json.
"""
import json

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, HasIdCondition

from automem.embedding.fastembed import FastEmbedProvider

rows = json.load(open("/tmp/fp_in.json"))
prov = FastEmbedProvider(dimension=768)
client = QdrantClient(url="http://qdrant:6333")
vecs = prov.generate_embeddings_batch([r["query"] for r in rows])
out = {}
for r, v in zip(rows, vecs):
    if not r["ids"]:
        out[r["key"]] = {}
        continue
    res = client.search(
        collection_name="memories",
        query_vector=v,
        query_filter=Filter(must=[HasIdCondition(has_id=r["ids"])]),
        limit=len(r["ids"]),
        with_payload=False,
    )
    out[r["key"]] = {str(p.id): p.score for p in res}
json.dump(out, open("/tmp/fp_out.json", "w"))
print("fullpool done", len(out), "model", prov.provider_name() if callable(getattr(prov, "provider_name", None)) else prov.provider_name)
