#!/usr/bin/env bash
set -euo pipefail

# Backup do volume Docker do ChromaDB em .tar.gz
# Uso:
#   ./tools/chroma/backup_chroma_volume.sh
#   ./tools/chroma/backup_chroma_volume.sh lumia-ufpb_chroma-data backups/chroma

VOLUME_NAME="${1:-lumia-ufpb_chroma-data}"
BACKUP_DIR="${2:-backups/chroma}"
TS="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/chroma_volume_${TS}.tar.gz"
OUT_BASE="$(basename "${OUT_FILE}")"

mkdir -p "${BACKUP_DIR}"

echo "[backup] volume: ${VOLUME_NAME}"
echo "[backup] output: ${OUT_FILE}"

docker run --rm \
  --entrypoint /bin/sh \
  -v "${VOLUME_NAME}:/source:ro" \
  -v "$(pwd)/${BACKUP_DIR}:/backup" \
  chromadb/chroma:1.5.3 -c "cd /source && tar -czf /backup/${OUT_BASE} ."

echo "[backup] concluido: ${OUT_FILE}"
