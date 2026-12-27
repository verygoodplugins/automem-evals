#!/usr/bin/env bash
# Synthetic diagnostics only. Use the prepared copy outside the checkout.
set -euo pipefail
cd "$(dirname "$0")"
export LAB_ROOT="$PWD/base"
export LAB_MODELS="${LAB_MODELS:-$PWD/models}"
export HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
unset PYTHONOPTIMIZE
if [[ ! -f revisions.txt ]] || ! grep -qx mode=lifecycle revisions.txt; then
    echo "Run the copy created by experiments/local_pilot/prepare_lab.sh lifecycle." >&2
    exit 1
fi
test -f "$LAB_MODELS/models--qdrant--bge-small-en-v1.5-onnx-q/refs/main"
test -f ./base/mcp-automem/node_modules/tsx/dist/loader.mjs
python -c 'import falkordb, qdrant_client, fastembed'
project="automem-lifecycle-$(python -c 'import uuid; print(uuid.uuid4().hex)')"
compose=(docker compose --env-file /dev/null -p "$project" -f base/automem-evals/experiments/controlled/compose.yaml)
echo "Starting isolated synthetic lab $project"
# Only this invocation's new, randomly named project is disposable.
trap '"${compose[@]}" down --volumes' EXIT
"${compose[@]}" up -d
for attempt in {1..60}; do
    if curl -fsS http://127.0.0.1:16338/readyz >/dev/null 2>&1 &&
        "${compose[@]}" exec -T graph redis-cli ping 2>/dev/null | grep -q PONG; then
        break
    fi
    sleep 1
done
curl -fsS http://127.0.0.1:16338/readyz >/dev/null
"${compose[@]}" exec -T graph redis-cli ping | grep -q PONG
for script in audit replay split geometry calibration; do
    python -u "checks/$script.py"
done
node --import ./base/mcp-automem/node_modules/tsx/dist/loader.mjs checks/payload.mts
python verify.py
