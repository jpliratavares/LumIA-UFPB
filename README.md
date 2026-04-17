# LumIA Monorepo

LumIA e um assistente academico com backend FastAPI, frontend React e analytics de duvidas com base em perguntas armazenadas no ChromaDB.

## Estrutura

```txt
apps/
  api/                  # Backend FastAPI + scripts SIGAA
    app/                # Modulo principal da API
    requirements.txt
  web/                  # Frontend React/Vite

tools/
  chroma/               # Backup, inspecao, limpeza e clustering das perguntas

docs/
  architecture/         # Arquitetura e decisoes
  operations/           # Operacao/manutencao
  reports/              # Relatorios gerados (top duvidas, etc)
  notes/                # Anotacoes e TODOs antigos
  legacy/               # Documentos antigos preservados

data/                   # Dados locais e indices
backups/                # Backups gerados
```

## Execucao

### 1) Backend

```bash
# WSL/Linux
cd /mnt/c/Users/user/Documents/Projetos/LumIA-UFPB
source venv/bin/activate
pip install -r apps/api/requirements.txt
python run.py
```

API em `http://localhost:8000`.

### 2) Frontend

```bash
cd apps/web
npm install
npm run dev
```

### 3) ChromaDB (Docker)

```bash
docker compose up -d chromadb
curl http://localhost:8001/api/v2/heartbeat
```

## Operacao de DB

Scripts em `tools/chroma`:

- `backup_chroma_volume.sh`: backup do volume docker `lumia-ufpb_chroma-data`
- `inspect_chroma.py`: inventario de colecoes e amostras
- `cleanup_questions.py`: limpeza seletiva de `lumia_questions` (`--apply` para executar)
- `cluster_top_doubts.py`: gera ranking de duvidas por materia em Markdown

Exemplos:

```bash
./tools/chroma/backup_chroma_volume.sh
./venv/bin/python tools/chroma/inspect_chroma.py --host localhost --port 8001
./venv/bin/python tools/chroma/cleanup_questions.py --subject CALCULO_I --from-date 2026-03-07 --to-date 2026-03-08
./venv/bin/python tools/chroma/cluster_top_doubts.py --subject CALCULO_I --days 30 --top-k 10 --fast --out docs/reports/top_duvidas_clusterizadas_calculo_i.md
```
