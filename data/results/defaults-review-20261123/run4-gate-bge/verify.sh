#!/bin/bash
# usage: ARM_GATE=x verify.sh ARM   (run from the defrev worktree)
R=/Users/jgarturo/Projects/OpenAI/automem-evals/data/results/defaults-review-20261123/run4-gate-bge
arm=$1
{
echo "=== verify $arm $(date -u +%FT%TZ)"
docker compose -p defrev_bge_gate -f docker-compose.yml -f $R/compose.override.yml exec -T flask-api sh -c 'for v in RECALL_RELEVANCE_GATE EMBEDDING_PROVIDER VECTOR_SIZE VECTOR_SIZE_AUTODETECT RECALL_RECENCY_BIAS JIT_ENRICHMENT_ENABLED SYNC_AUTO_REPAIR CONSOLIDATION_DECAY_INTERVAL_SECONDS CONSOLIDATION_CREATIVE_INTERVAL_SECONDS CONSOLIDATION_CLUSTER_INTERVAL_SECONDS CONSOLIDATION_FORGET_INTERVAL_SECONDS IDENTITY_SYNTHESIS_ENABLED; do echo "$v=$(printenv $v)"; done; echo "OPENAI_API_KEY_len=$(printenv OPENAI_API_KEY | wc -c)"; echo "VOYAGE_API_KEY_len=$(printenv VOYAGE_API_KEY | wc -c)"; ls /app/.env.bench 2>/dev/null || echo "no /app/.env.bench"; python -c "import automem.config as c; print(\"config.RECALL_RELEVANCE_GATE=\", c.RECALL_RELEVANCE_GATE)"'
docker compose -p defrev_bge_gate -f docker-compose.yml -f $R/compose.override.yml logs flask-api 2>&1 | grep -E "Embedding provider:|Auto-selected fastembed" | tail -2
docker inspect -f 'container_started={{.State.StartedAt}} id={{.Id}}' defrev_bge_gate-flask-api-1
curl -s http://127.0.0.1:8430/health | python3 -c "import json,sys;d=json.load(sys.stdin);print('health', d['memory_count'],d['vector_count'],d['enrichment'],d['vector_dimensions'])"
docker exec defrev_bge_gate-falkordb-1 redis-cli GRAPH.QUERY memories "MATCH ()-[r]->() RETURN type(r), count(r) ORDER BY type(r)" | tr '\n' ' '
echo
} >> $R/verify.log 2>&1
