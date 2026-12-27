#!/usr/bin/env bash
# Replay saved public traces on local readers without starting services.
set -euo pipefail
work=$(cd "${1:?Pass the rank capture directory}" && pwd)
cd "$(dirname "$0")"
py=${PYTHON:-"$work/venv/bin/python"}
out=$(mktemp -d "$work/rank.XXXXXXXX")
echo "Downstream results in $out"
export AUTOMEM_VERIFIER_MODEL_DIR="$work/verifier"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
for size in large base; do
  "$py" rank_eval.py --model "$work/$size" --size "$size" --trace "$work/http.gz" \
    --dataset "$work/lme.json" --output "$out/$size.jsonl"
  "$py" rank_report.py --size "$size" --dataset "$work/lme.json" --output "$out/$size.json" "$out/$size.jsonl"
done
"$py" rank_eval.py --previous --model "$work/large" --size large --trace "$work/previous.gz" \
  --dataset "$work/locomo10.json" --output "$out/previous.jsonl"
"$py" rank_report.py --previous --size large --dataset "$work/locomo10.json" --output "$out/previous.json" "$out/previous.jsonl"
"$py" rank_timing.py --trace "$work/http.gz" --dataset "$work/lme.json" --model "$work/large" --output "$out/timing.json"
echo "Aggregate results saved in $out"
