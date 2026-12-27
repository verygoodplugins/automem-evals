#!/usr/bin/env bash
# Replay a completed aware_capture.py run. No running AutoMem server required here.
set -euo pipefail
work=$(cd "${1:?Pass the aware capture directory}" && pwd)
cd "$(dirname "$0")"
py=${PYTHON:-"$work/venv/bin/python"}
out=$(mktemp -d "$work/answers.XXXXXXXX")
echo "Downstream results in $out"
export AUTOMEM_EVIDENCE_MODEL_DIR="$work/qa" AUTOMEM_VERIFIER_MODEL_DIR="$work/verifier"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
for size in large base; do
  for split in calibration test; do
    scopes=(conv-41 conv-42)
    if [[ $split == test ]]; then scopes=(conv-43 conv-44 conv-47 conv-48 conv-49 conv-50); fi
    "$py" aware_eval.py --locomo "$work/locomo10.json" --trace "$work/http.gz" \
      --size "$size" --model "$work/$size" --scopes "${scopes[@]}" --output "$out/${size}_$split.jsonl"
  done
  "$py" aware_report.py --locomo "$work/locomo10.json" --size "$size" --calibration "$out/${size}_calibration.jsonl" \
    --test "$out/${size}_test.jsonl" --output "$out/$size.json"
done
"$py" aware_context.py --trace "$work/http.gz" --locomo "$work/locomo10.json" --base "$work/base" --output "$out/context.json"
"$py" aware_timing.py --trace "$work/http.gz" --large "$work/large" --base "$work/base" --output "$out/timing.json"
echo "Aggregate results saved in $out"
