"""Embedding micro-benchmark, run INSIDE an API container via `docker exec -i ... python - < microbench.py`.

Reads texts from stdin-provided env path /tmp/mb_texts.json (copied in with docker cp), embeds them
with the same FastEmbed model the container's provider uses (by VECTOR_SIZE), batch size 100,
one warm-up batch excluded. Prints JSON with texts/sec.
"""

import json
import os
import time

from fastembed import TextEmbedding

MODELS = {768: "BAAI/bge-base-en-v1.5", 1024: "BAAI/bge-large-en-v1.5"}
dim = int(os.environ["VECTOR_SIZE"])
texts = json.load(open("/tmp/mb_texts.json"))
m = TextEmbedding(model_name=MODELS[dim], cache_dir=os.environ["AUTOMEM_MODELS_DIR"])
list(m.embed(texts[:20], batch_size=20))  # warm-up
t0 = time.time()
n = 0
for i in range(0, len(texts), 100):
    out = list(m.embed(texts[i : i + 100], batch_size=100))
    n += len(out)
dt = time.time() - t0
print(json.dumps({"model": MODELS[dim], "texts": n, "seconds": round(dt, 2), "texts_per_sec": round(n / dt, 2), "cpus": len(os.sched_getaffinity(0))}))
