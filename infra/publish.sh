#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${DEPLOY_HOST:?}" "${DEPLOY_USER:?}" "${SSH_PRIVATE_KEY:?}" "${SSH_KNOWN_HOSTS:?}"
[[ "$DEPLOY_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && "$DEPLOY_USER" =~ ^[a-z_][a-z0-9_-]*$ ]]
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]]
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
printf '%s\n' "$SSH_PRIVATE_KEY" > "$temp/key"
printf '%s\n' "$SSH_KNOWN_HOSTS" > "$temp/known_hosts"
unset SSH_PRIVATE_KEY SSH_KNOWN_HOSTS
paths=(apps/api run.py server.py token_limits.json .dockerignore compose.backend.yml chroma.docker.yaml infra)
if git cat-file -e "$GITHUB_SHA:docs/articles" 2>/dev/null; then paths+=(docs/articles); fi
git archive "$GITHUB_SHA" "${paths[@]}" |
  ssh -T -i "$temp/key" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=15 \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$temp/known_hosts" \
    "$DEPLOY_USER@$DEPLOY_HOST" \
    "set -eu; umask 077; cd ~/lumia/releases; dir=\$(mktemp -d $GITHUB_SHA.XXXXXX); cd \"\$dir\"; tar -xf -; bash infra/release.sh"
