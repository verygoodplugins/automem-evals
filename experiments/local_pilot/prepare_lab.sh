#!/usr/bin/env bash
# Export committed sources to an isolated research directory. No checkout is modified.
set -euo pipefail
if [[ $# != 2 || ( $1 != lifecycle && $1 != controlled ) || $2 != /* ]]; then
    echo "Usage: bash prepare_lab.sh lifecycle|controlled /absolute/path/to/new-directory" >&2
    exit 2
fi
mode=$1
out=$2
evals=$(cd "$(dirname "$0")/../.." && pwd -P)
repos=${AUTOMEM_REPOS:-$(dirname "$evals")}
product=db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb
client=c0ed7b7d5e3024ed5fe380b7967c07adf65d14b5
revision=$(git -C "$evals" rev-parse HEAD)
require_revision() {
    git -C "$1" cat-file -e "$2^{commit}" || {
        echo "Missing commit $2 in $1. Fetch it before continuing." >&2
        exit 1
    }
}
require_revision "$repos/automem" "$product"
if [[ $mode == lifecycle ]]; then
    require_revision "$repos/mcp-automem" "$client"
fi
# Require a fresh location outside any checkout. Do not copy .env or untracked data.
if git -C "$(dirname "$out")" rev-parse --git-dir >/dev/null 2>&1; then
    echo "Choose a new directory outside of any Git repository." >&2
    exit 1
fi
umask 077
mkdir "$out"
mkdir -p "$out/base/automem" "$out/base/automem-evals"
git -C "$evals" archive "$revision" -- experiments/controlled experiments/original_index_eval \
    runners/beam_retrieval_eval.py data/seed_memories/corpus_v1.embedded.jsonl |
    tar -xf - -C "$out/base/automem-evals"
patch="$out/base/automem-evals/experiments/controlled/automem.patch"
if [[ $mode == lifecycle ]]; then
    git -C "$evals" archive "$revision:experiments/lifecycle" | tar -xf - -C "$out"
    git -C "$repos/automem" archive "$product" -- automem app.py consolidation.py |
        tar -xf - -C "$out/base/automem"
    git -C "$out/base/automem" apply --no-index --include=automem/api/consolidation.py \
        --include=consolidation.py "$patch"
    mkdir "$out/base/mcp-automem"
    git -C "$repos/mcp-automem" archive "$client" -- package.json package-lock.json src |
        tar -xf - -C "$out/base/mcp-automem"
else
    git -C "$repos/automem" archive "$product" | tar -xf - -C "$out/base/automem"
    git -C "$out/base/automem" apply --no-index "$patch"
fi
printf 'mode=%s\nautomem-evals=%s\nautomem=%s\n' "$mode" "$revision" "$product" > "$out/revisions.txt"
if [[ $mode == lifecycle ]]; then
    echo "mcp-automem=$client" >> "$out/revisions.txt"
fi
echo "Prepared $mode lab in $out"
