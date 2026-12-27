#!/usr/bin/env bash
# Replay only the downstream stages with previously downloaded assets and captured results.
set -euo pipefail
work=$(cd "${1:?Pass the prior reader run directory}" && pwd)
cd "$(dirname "$0")"
py=${PYTHON:-"$work/venv/bin/python"}
out=$(mktemp -d "$work/packing.XXXXXXXX")
echo "Reader experiments in $out"
export AUTOMEM_EVIDENCE_MODEL_DIR="$work/qa"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
for size in small base; do
  for kind in locomo additional longmem; do
    dataset=locomo10
    if [[ $kind == longmem ]]; then dataset=lme; fi
    "$py" packing_eval.py --size "$size" --model "$work/$size" --kind "$kind" \
      --dataset "$work/$dataset.json" --trace "$work/$kind.gz" --output "$out/${size}_$kind.jsonl"
  done
  "$py" packing_report.py --size "$size" --output "$out/$size.json" "$out/${size}_"*.jsonl
done
"$py" packing_budget.py --directory "$work" --locomo "$work/locomo10.json" --longmem "$work/lme.json" --small "$work/small" --output "$out/budget.json"
"$py" packing_timing.py --directory "$work" --base "$work/base" --small "$work/small" --output "$out/timing.json"
echo "Aggregate results saved in $out"
