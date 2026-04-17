# Chroma Maintenance

## Pre-requisitos

- Docker Engine ativo
- Container `chromadb` em execucao (`docker compose up -d chromadb`)
- Python da venv do projeto

## Backup

```bash
./tools/chroma/backup_chroma_volume.sh
```

Saida padrao: `backups/chroma/chroma_volume_YYYYMMDD_HHMMSS.tar.gz`

## Inspecao

```bash
./venv/bin/python tools/chroma/inspect_chroma.py --host localhost --port 8001
```

## Limpeza seletiva (dry-run)

```bash
./venv/bin/python tools/chroma/cleanup_questions.py \
  --subject CALCULO_I \
  --from-date 2026-03-07 \
  --to-date 2026-03-08
```

Para aplicar de fato, adicionar `--apply`.

## Clusterizacao de top duvidas

Modo rapido (sem embeddings):

```bash
./venv/bin/python tools/chroma/cluster_top_doubts.py \
  --subject CALCULO_I \
  --days 30 \
  --top-k 10 \
  --fast \
  --out docs/reports/top_duvidas_clusterizadas_calculo_i.md
```

Modo semantico (embeddings): remover `--fast`.
