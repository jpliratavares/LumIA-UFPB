#!/usr/bin/env bash
# Ubuntu 24.04, run once as the dedicated deployment user.
set -euo pipefail
umask 077
if ! docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y docker.io docker-compose-v2 curl openssl
  sudo systemctl enable --now docker
fi
mkdir -p "$HOME/lumia/releases"
file="$HOME/lumia/runtime.env"
if [[ ! -e "$file" ]]; then
  {
    echo "SECRET_KEY=$(openssl rand -hex 48)"
    echo "ADMIN_PASSWORD=$(openssl rand -hex 32)"
    echo 'LUMIA_API_MODE=closed'
    echo 'GROQ_API_KEY='
  } > "$file"
fi
chmod 600 "$file"
docker info >/dev/null || { echo 'Configure Docker access for the deployment user and reconnect.' >&2; exit 1; }
