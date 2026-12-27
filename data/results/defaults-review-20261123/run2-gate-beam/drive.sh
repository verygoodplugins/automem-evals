#!/bin/bash
# Driver: recreate only flask-api per arm, verify config, run NL + kw BEAM retrieval proxy concurrently.
set -u
R=/Users/jgarturo/Projects/OpenAI/automem-evals/data/results/defaults-review-20261123/run2-gate-beam
EV=/Users/jgarturo/Projects/OpenAI/automem-evals
WT=/Users/jgarturo/Projects/OpenAI/automem.worktrees/sweep-dev-pr289
P=automem_eval_sweep_beam
C=automem_eval_sweep_beam-flask-api-1
TOKEN=$(grep -E '^AUTOMEM_API_TOKEN=' /Users/jgarturo/Projects/OpenAI/automem/.env | cut -d= -f2- | tr -d '"'"'"'')
log(){ echo "[$(date +%H:%M:%S)] $*" | tee -a $R/drive.log; }
for arm in "$@"; do
  case $arm in base_q|base_q_repeat) ov=$R/arm-base.override.yml;; gate040_q) ov=$R/arm-gate040.override.yml;; esac
  log "recreate $arm with $(basename $ov)"
  docker compose -p $P --project-directory $WT -f $WT/docker-compose.yml -f $EV/data/matrix_stacks/sweep-beam-8303.override.yml -f $ov up -d --no-deps --force-recreate flask-api >> $R/drive.log 2>&1
  for i in $(seq 1 60); do curl -sf -o /dev/null http://localhost:8303/health && break; sleep 2; done
  sleep 3
  {
    echo "== $arm verification $(date -u +%FT%TZ)"
    docker exec $C printenv RECALL_RELEVANCE_GATE VOYAGE_INPUT_TYPES RECALL_RECENCY_BIAS JIT_ENRICHMENT_ENABLED CONSOLIDATION_DECAY_INTERVAL_SECONDS CONSOLIDATION_CREATIVE_INTERVAL_SECONDS CONSOLIDATION_CLUSTER_INTERVAL_SECONDS CONSOLIDATION_FORGET_INTERVAL_SECONDS IDENTITY_SYNTHESIS_ENABLED EMBEDDING_PROVIDER VOYAGE_MODEL | paste -sd' ' -
    docker logs $C 2>&1 | grep -E "Voyage input_type|Embedding provider:|Consolidation scheduler" | cut -c1-200
    curl -s http://localhost:8303/health | python3 -c "import json,sys;d=json.load(sys.stdin);print('health',{k:d.get(k) for k in ('status','memory_count','vector_count','falkordb','qdrant')}, json.dumps(d)[:600])"
    curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8303/enrichment/status | head -c 400; echo
  } >> $R/verification.txt 2>&1
  tail -8 $R/verification.txt | tee -a $R/drive.log >/dev/null
  log "eval $arm NL+kw start"
  ( cd $EV && python3 runners/beam_retrieval_eval.py eval --manifest $R/$arm/manifest.json --endpoint http://localhost:8303 --token "$TOKEN" > $R/$arm.eval.log 2>&1 ) &
  p1=$!
  ( cd $EV && python3 runners/beam_retrieval_eval.py eval --manifest $R/$arm-kw/manifest.json --endpoint http://localhost:8303 --token "$TOKEN" > $R/$arm-kw.eval.log 2>&1 ) &
  p2=$!
  wait $p1; e1=$?; wait $p2; e2=$?
  docker logs $C > $R/$arm.container.log 2>&1
  ok=$(grep -c 'api.voyageai.com/v1/embeddings "HTTP/1.1 200' $R/$arm.container.log)
  bad=$(grep 'api.voyageai.com' $R/$arm.container.log | grep -vc '"HTTP/1.1 200')
  oai=$(grep -c 'api.openai.com' $R/$arm.container.log)
  warn=$(grep -ciE 'embedding.*(fail|error|warn)|Traceback' $R/$arm.container.log)
  log "eval $arm done exit NL=$e1 kw=$e2 voyage200=$ok voyage_non200=$bad openai_calls=$oai embed_warn_or_tb=$warn"
done
log "ALL DONE"
