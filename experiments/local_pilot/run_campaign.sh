#!/usr/bin/env bash
# Warm, synthetic store shadow only. All Docker resources are per invocation.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
repo=${AUTOMEM_REPO:-"$here/../../../automem"}
root=$(cd "${1:?Pass the absolute campaign directory from the cold run}" && pwd -P)
shift
[[ $# == 0 || ( $# == 1 && $1 == --short ) ]]
[[ -f "$root/30d-500/warm.json" ]]
if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then
    echo "Expected a private campaign directory outside Git" >&2
    exit 2
fi
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]]
lab=$(mktemp -d "$root/db.XXXXXXXX")
mkdir "$lab/server"
git -C "$repo" archive db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb -- automem consolidation.py | tar -xf - -C "$lab/server"
cp "$here/../decay_batching/compose.yaml" "$lab"
python=$(command -v python3)
cd "$lab"
project="pilot-campaign-$("$python" -c 'import uuid; print(uuid.uuid4().hex)')"
stack=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
trap '"${stack[@]}" down -v' EXIT
"${stack[@]}" up -d
graph=$("${stack[@]}" port graph 6379)
vectors=$("${stack[@]}" port vectors 6333)
[[ "$graph" == 127.0.0.1:* && "$vectors" == 127.0.0.1:* ]]
for _ in {1..60}; do
    if curl --noproxy '*' -fsS "http://$vectors/readyz" >/dev/null 2>&1 &&
        "${stack[@]}" exec -T graph redis-cli ping 2>/dev/null | grep -q PONG; then
        env -i HOME="$PWD" PATH="$PATH" PYTHONNOUSERSITE=1 PYTHONPATH="$lab/server:$here/../.." \
            PILOT_SHADOW="$graph,$vectors" "$python" -B -m experiments.local_pilot.campaign \
            "$root" --stores "${graph##*:}" "${vectors##*:}" "$@"
        exit 0
    fi
    sleep 1
done
exit 1
