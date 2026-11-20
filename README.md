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

### 4) Stack completa (Docker Compose)

```bash
docker compose up -d
```

- API: `http://localhost:8000`
- Web (Nuclo/Vite): `http://localhost:8080`
- Chroma: `http://localhost:8001`

**Frontend no container:** o Vite usa observacao por eventos do sistema de arquivos (sem polling por padrao), para reduzir CPU em idle. Se voce editar arquivos no Windows e o hot reload nao atualizar o navegador, copie `docker-compose.override.example.yml` para `docker-compose.override.yml` e defina `VITE_DEV_POLLING=1` (intervalo sugerido: 1000 ms).

**Dependencias do web:** apos alterar `apps/web/package-lock.json`, rode `docker compose build web` antes de subir de novo.

**Alternativa mais leve:** rode `npm run dev` em `apps/web` no host e deixe no Docker apenas `api` + `chromadb` (watch nativo, sem bind mount do frontend).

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
