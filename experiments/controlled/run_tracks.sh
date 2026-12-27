#!/usr/bin/env bash
# Launch only the dedicated local experiment containers.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-smoke}" in
  smoke|full|efficiency|reader|packing|aware|rank) mode=${1:-smoke} ;;
  *) echo 'Usage: bash run_tracks.sh [smoke|full|efficiency|reader|packing|aware|rank]' >&2; exit 2 ;;
esac
test -f ../../../automem/automem/search/recall_policy.py || {
  echo "The sibling automem checkout with the policy changes is required." >&2
  exit 1
}
docker compose version
work=$(mktemp -d "${TMPDIR:-/tmp}/automem-tracks.XXXXXXXX")
work=$(cd "$work" && pwd)
echo "Results and temporary inputs in $work"
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r requirements.txt
"$py" -m unittest discover
"$py" cache_model.py "$work/models"
mkdir "$work/qa"
qa=https://huggingface.co/onnx-community/tinyroberta-squad2-ONNX/resolve/7c9f69b7e6228375169a4553bcfa6639152e3a69
curl -fsSL "$qa/tokenizer.json" -o "$work/qa/tokenizer.json"
curl -fsSL "$qa/onnx/model_quantized.onnx" -o "$work/qa/model_quantized.onnx"
if [[ $mode == efficiency || $mode == reader || $mode == packing || $mode == aware || $mode == rank ]]; then
  test -f ../../../automem/automem/search/evidence_verifier.py || {
    echo "The sibling automem checkout with the verifier changes is required." >&2
    exit 1
  }
  mkdir "$work/verifier"
  verifier=https://huggingface.co/onnx-community/bert-base-uncased-squad2-ONNX/resolve/f48ba2156677a06eed56b16137d9260419aca6a8
  curl -fsSL "$verifier/tokenizer.json" -o "$work/verifier/tokenizer.json"
  curl -fsSL "$verifier/onnx/model_quantized.onnx" -o "$work/verifier/model_quantized.onnx"
fi
if [[ $mode == reader || $mode == packing || $mode == aware || $mode == rank ]]; then
  sizes=(small base)
  if [[ $mode == aware || $mode == rank ]]; then sizes=(base large); fi
  for size in "${sizes[@]}"; do
    rev=$("$py" -c 'from local_reader import REVISIONS; import sys; print(REVISIONS[sys.argv[1]])' "$size")
    url="https://huggingface.co/Xenova/flan-t5-$size/resolve/$rev"
    if [[ $size == large ]]; then
      url="https://huggingface.co/dmmagdal/flan-t5-large-onnx-js-quantized/resolve/$rev"
    fi
    mkdir "$work/$size"
    for file in tokenizer.json onnx/encoder_model_quantized.onnx onnx/decoder_model_merged_quantized.onnx; do
      curl -fsSL --retry 2 "$url/$file" -o "$work/$size/${file##*/}"
    done
  done
fi
if [[ $mode != smoke ]]; then
  hf=https://huggingface.co/datasets
  curl -fsSL https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json -o "$work/locomo10.json"
  if [[ $mode != aware ]]; then
    curl -fsSL "$hf/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json" -o "$work/lme.json"
  fi
  if [[ $mode != packing && $mode != aware && $mode != rank ]]; then
    curl -fsSL "$hf/Mohammadta/BEAM/resolve/3205395e897e7318c7b094ef4e6047b9b82dbb03/data/100K-00000-of-00001.parquet" -o "$work/beam.parquet"
  fi
fi

project="automem-tracks-$("$py" -c 'import uuid; print(uuid.uuid4().hex[:12])')"
compose=(docker compose -p "$project" -f compose.yaml)
trap '"${compose[@]}" down -v' EXIT
"${compose[@]}" up -d
for attempt in {1..60}; do
  if curl -fsS http://127.0.0.1:16338/readyz >/dev/null 2>&1 &&
     "${compose[@]}" exec -T graph redis-cli ping 2>/dev/null | grep -q PONG; then
    break
  fi
  sleep 1
done
curl -fsS http://127.0.0.1:16338/readyz
"${compose[@]}" exec -T graph redis-cli ping | grep -q PONG
run_tracks() {
  local name=$1
  shift
  "$py" tracks.py --cache "$work/models" --model "$work/qa" --output "$work/$name.json" "$@"
}
run_efficiency() {
  local name=$1
  shift
  "$py" efficiency.py --cache "$work/models" --model "$work/qa" --verifier "$work/verifier" \
    --output "$work/$name.json" "$@"
}
run_replay() {
  local name=$1
  shift
  "$py" reader_replay.py --cache "$work/models" --model "$work/qa" --verifier "$work/verifier" \
    --output "$work/$name.json" "$@"
}
if [[ $mode == smoke ]]; then
  run_tracks smoke --synthetic
elif [[ $mode == rank ]]; then
  "$py" rank_capture.py --cache "$work/models" --model "$work/qa" --verifier "$work/verifier" \
    --longmem "$work/lme.json" --trace "$work/http.gz" --output "$work/retrieval.json"
  "$py" aware_capture.py --cache "$work/models" --model "$work/qa" --verifier "$work/verifier" \
    --locomo "$work/locomo10.json" --trace "$work/previous.gz" --output "$work/previous-retrieval.json"
  bash run_rank.sh "$work"
  exit 0
elif [[ $mode == aware ]]; then
  "$py" aware_capture.py --cache "$work/models" --model "$work/qa" --verifier "$work/verifier" \
    --locomo "$work/locomo10.json" --trace "$work/http.gz" --output "$work/retrieval.json"
  bash run_aware.sh "$work"
  exit 0
elif [[ $mode == reader || $mode == packing ]]; then
  run_replay locomo --synthetic --locomo "$work/locomo10.json" --trace "$work/locomo.gz"
  run_replay additional --additional "$work/locomo10.json" --trace "$work/additional.gz"
  run_replay longmem --longmem "$work/lme.json" --trace "$work/longmem.gz"
  if [[ $mode == packing ]]; then
    bash run_packing.sh "$work"
    exit 0
  fi
  run_replay beam --beam "$work/beam.parquet"
  run_replay beam10 --beam "$work/beam.parquet" --beam-limit 10
  run_replay timing --synthetic --locomo "$work/locomo10.json" --timing 2
  "$py" reader_visibility.py --directory "$work" --locomo "$work/locomo10.json" --longmem "$work/lme.json" \
    --model "$work/small" --base "$work/base" --output "$work/visibility.json"
  for size in small base; do
    for kind in locomo additional longmem; do
      dataset=locomo10
      if [[ $kind == longmem ]]; then dataset=lme; fi
      "$py" reader_score.py --size "$size" --model "$work/$size" --dataset "$work/$dataset.json" \
        --kind "$kind" --trace "$work/$kind.gz" --output "$work/${size}_$kind.json"
    done
  done
elif [[ $mode == efficiency ]]; then
  run_efficiency locomo --synthetic --locomo "$work/locomo10.json"
  run_efficiency longmem --longmem "$work/lme.json"
  run_efficiency beam --beam "$work/beam.parquet"
  run_efficiency beam10 --beam "$work/beam.parquet" --beam-limit 10
  run_efficiency additional --additional "$work/locomo10.json"
  run_efficiency audit --audit --locomo "$work/locomo10.json" --longmem "$work/lme.json"
  run_efficiency reuse --reuse --locomo "$work/locomo10.json"
  run_efficiency reuse_extra --reuse --additional "$work/locomo10.json"
  run_efficiency reuse_lme --reuse --longmem "$work/lme.json"
  run_efficiency timing --synthetic --locomo "$work/locomo10.json" --timing 2
else
  public=(--longmem "$work/lme.json" --locomo "$work/locomo10.json")
  run_tracks native --synthetic "${public[@]}"
  run_tracks beam --beam "$work/beam.parquet"
  run_tracks beam10 --beam "$work/beam.parquet" --beam-limit 10
  run_tracks union --profile union --audit "${public[@]}"
  run_tracks mutual --profile mutual "${public[@]}"
fi
echo "Aggregate results saved in $work"
