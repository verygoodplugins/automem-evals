#!/usr/bin/env bash
# Synthetic only. Run after prepare_lab.sh lifecycle, using its Python environment.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "${1:?Pass the absolute path to the prepared lifecycle lab}"
shift
[[ $# == 0 || ( $# == 1 && ( $1 == --generated || $1 == --audit || $1 == --selective ) ) ]]
if git rev-parse --git-dir >/dev/null 2>&1 || ! grep -qx mode=lifecycle revisions.txt ||
    ! grep -qx automem=db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb revisions.txt; then
    echo "Expected the pinned disposable lifecycle export outside Git" >&2
    exit 2
fi
project="pilot-briefing-$(python -c 'import uuid; print(uuid.uuid4().hex)')"
compose=(docker compose --env-file /dev/null -p "$project" -f base/automem-evals/experiments/controlled/compose.yaml)
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
    unix://*) ;;
    *) echo "Use a local Docker daemon" >&2; exit 2 ;;
esac
export LAB_ROOT="$PWD/base" LAB_MODELS="$PWD/models" HF_HUB_OFFLINE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONNOUSERSITE=1
unset PYTHONOPTIMIZE PYTHONPATH
trap '"${compose[@]}" down --volumes' EXIT
"${compose[@]}" up -d
for _ in {1..60}; do
    if curl --noproxy '*' -fsS http://127.0.0.1:16338/readyz >/dev/null 2>&1 &&
        "${compose[@]}" exec -T graph redis-cli ping 2>/dev/null | grep -q PONG; then
        python -B -u "$here/briefing.py" "$@"
        exit 0
    fi
    sleep 1
done
echo "Disposable stores failed readiness" >&2
exit 1
