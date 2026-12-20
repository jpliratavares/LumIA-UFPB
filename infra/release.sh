#!/usr/bin/env bash
# Run from the extracted commit on a dedicated Linux server.
set -euo pipefail
root="$HOME/lumia"
release="$(pwd -P)"
cd "$root"
exec 9>"$root/deploy.lock"
flock -w 300 9
previous=$(readlink -f current || true)
compose() {
  docker compose --project-name lumia-pilot --env-file "$root/runtime.env" \
    -f "$1/compose.backend.yml" -f "$1/infra/edge.yml" "${@:2}"
}
start() {
  compose "$1" up --build -d --wait --wait-timeout 240 || return 1
  curl -fsS --max-time 6 http://127.0.0.1:8100/readyz || return 1
  curl -fsS --retry 6 --retry-all-errors --retry-max-time 90 --max-time 10 \
    https://api.lumia.jplt.dev/readyz | python3 -c 'import json,sys; sys.exit(json.load(sys.stdin).get("status") != "ready")'
}
compose "$release" config -q
if ! start "$release"; then
  echo 'Deployment failed; checking previous release.' >&2
  if [[ -f "$previous/compose.backend.yml" && "$previous" != "$release" ]]; then
    start "$previous" || echo 'Rollback failed. Manual recovery required.' >&2
  else
    compose "$release" stop
  fi
  exit 1
fi
ln -sfn "$release" "$root/current"
