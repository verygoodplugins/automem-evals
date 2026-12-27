#!/usr/bin/env bash
# Synthetic data only. Requires a local Docker daemon and a local AutoMem clone.
set -euo pipefail
case ${1:-compare} in
  compare|timing|validate) mode=${1:-compare} ;;
  *) echo "Use compare, timing or validate" >&2; exit 1 ;;
esac
case ${2:-} in
  "") transport=default ;;
  --keepalive) transport=keepalive ;;
  *) echo "Optional second argument: --keepalive" >&2; exit 1 ;;
esac
here=$(cd "$(dirname "$0")" && pwd -P)
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]] || {
    echo "Use a local Docker daemon" >&2
    exit 2
}
repo=${AUTOMEM_REPO:-"$here/../../../automem"}
pin=db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb
git -C "$repo" cat-file -e "$pin^{commit}" || {
    echo "Set AUTOMEM_REPO to a local AutoMem clone containing $pin." >&2
    exit 1
}
python=$(command -v python3)
"$python" -c 'import dotenv, falkordb, qdrant_client'
umask 077
lab=$(mktemp -d "${TMPDIR:-/tmp}/automem-decay.XXXXXXXX")
mkdir "$lab/server"
git -C "$repo" archive "$pin" -- automem consolidation.py | tar -xf - -C "$lab/server"
cp "$here/probe.py" "$here/compose.yaml" "$lab"
script=probe.py
if [[ "$mode" == validate ]]; then
    script=validate.py
    cp "$here/$script" "$lab"
fi
cd "$lab"
project="decay-$("$python" -c 'import uuid; print(uuid.uuid4().hex)')"
stack=(docker compose --env-file /dev/null -p "$project" -f compose.yaml)
echo "Trial files in $PWD"
echo "Isolated Docker project $project"
trap '"${stack[@]}" down -v' EXIT
"${stack[@]}" up -d
graph=$("${stack[@]}" port graph 6379)
vectors=$("${stack[@]}" port vectors 6333)
[[ "$graph" == 127.0.0.1:* && "$vectors" == 127.0.0.1:* ]]
for _ in {1..30}; do
    if curl --noproxy '*' -fsS "http://$vectors/readyz" >/dev/null 2>&1 &&
        "${stack[@]}" exec -T graph redis-cli ping 2>/dev/null | grep -q PONG; then
        break
    fi
    sleep 1
done
curl --noproxy '*' -fsS "http://$vectors/readyz" >/dev/null
"${stack[@]}" exec -T graph redis-cli ping | grep -q PONG
env -i HOME="$PWD" PATH="$PATH" "$python" -B "$script" "$mode" "${graph##*:}" "${vectors##*:}" "$transport"
