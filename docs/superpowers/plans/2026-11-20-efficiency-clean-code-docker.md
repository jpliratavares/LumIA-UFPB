# Plano de ação — eficiência, Docker e clean code

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduzir custo de CPU/RAM/disco em desenvolvimento Docker, eliminar código morto e dívidas estruturais, e deixar limites arquiteturais explícitos — sem quebrar o fluxo E2E atual (Nuclo + FastAPI + Chroma).

**Architecture:** Trabalho em **fatias independentes** (uma PR por fase ou subfase), sempre em branch `feat/*` ou `fix/*`. Prioridade: ganhos rápidos de DevOps → remoção de legado sem impacto no build ativo → refactors internos com testes existentes → melhorias de produto/documentação. Não misturar refactor grande com mudança de contrato HTTP público.

**Tech Stack:** Docker Compose, Vite 8, Nuclo, FastAPI, SQLite (`learning_store`), ChromaDB, SentenceTransformers/PyTorch CPU, pytest, `npm run typecheck` / `npm test` (web).

## Global Constraints

- Nunca commitar em `main`/`master`; caminho é PR.
- Não alterar contratos HTTP públicos sem tarefa explícita e testes de rota.
- Preservar `index.html` → `src/nuclo/main.ts` como UI canônica até decisão contrária documentada.
- Manter `USE_CHROMADB=true` e persistência Chroma via `chroma.docker.yaml` / volume `chroma-data`.
- E2E manual mínimo após cada fatia: login (ou dev), dashboard, uma pergunta no chat, uma rota analytics ou admin se tocada.
- Ignorar mudanças locais não relacionadas (`token_limits.json`, etc.) nas PRs deste plano.

---

## Visão geral (fases e dependências)

```mermaid
flowchart LR
  F1[Fase 1 Dev Docker]
  F2[Fase 2 Legado]
  F3[Fase 3 Runtime API]
  F4[Fase 4 Refactor interno]
  F5[Fase 5 Produto e docs]
  F1 --> F3
  F2 --> F4
  F3 --> F4
  F4 --> F5
```

| Fase | Nome | Esforço | Risco | Valor |
|------|------|---------|-------|-------|
| 1 | Dev/Docker (Chokidar, compose, web start) | S | Baixo | CPU idle, restart mais rápido |
| 2 | Remoção/arquivo de legado | M | Médio* | Clareza, menos confusão |
| 3 | Eficiência runtime API | M | Baixo | RAM, imagem menor (parcial) |
| 4 | Clean code backend (módulos) | L | Médio | Manutenção |
| 5 | Proposta cognitiva + operação SIGAA | L | Alto** | Alinhamento produto |

\* Médio se a matriz E2E de rotas Nuclo estiver incompleta antes do delete.  
\*\* Alto só nas fatias que alteram política de chat ou sync; docs/ADR são baixo risco.

---

## Fase 1 — Dev/Docker (ganho imediato)

### Objetivo

Menos CPU em idle no container `web`, restart previsível, documentar quando usar polling.

### Task 1.1: Watch do Vite explícito e polling opt-in

**Files:**
- Modify: `apps/web/vite.config.ts`
- Modify: `docker-compose.yml`
- Create: `docker-compose.override.example.yml` (opcional, não commitar secrets)

**Interfaces:**
- Env: `VITE_DEV_POLLING=1` ativa polling; ausência = eventos nativos (Chokidar sem scan periódico).
- `server.watch.interval` só quando polling ativo (sugestão default **1000** ms se polling ligado).

- [ ] **Step 1:** Adicionar em `vite.config.ts`:

```ts
const usePolling = process.env.VITE_DEV_POLLING === '1';
// dentro de server:
watch: {
  usePolling,
  interval: usePolling ? Number(process.env.VITE_DEV_POLLING_INTERVAL ?? 1000) : undefined,
},
```

- [ ] **Step 2:** Remover `CHOKIDAR_USEPOLLING` e `CHOKIDAR_INTERVAL` do `docker-compose.yml` (service `web`).
- [ ] **Step 3:** Documentar no `README.md` (seção Docker): três modos — (a) web no host; (b) web no Docker sem polling; (c) override com `VITE_DEV_POLLING=1` se HMR falhar no Windows.
- [ ] **Step 4:** Verificar HMR: editar `apps/web/src/nuclo/main.ts`, salvar, confirmar reload no browser.
- [ ] **Step 5:** Commit em `fix/vite-watch-polling-opt-in`.

**Verificação:** `docker stats --no-stream` — comparar CPU% do `lumia-ufpb-web-1` em idle antes/depois (anotar no corpo da PR).

---

### Task 1.2: Parar `npm ci` a cada start do web

**Files:**
- Modify: `docker-compose.yml` (service `web` `command`)
- Modify: `apps/web/Dockerfile` (garantir `npm ci` no build)

- [ ] **Step 1:** Trocar command para `exec npm run dev -- --host 0.0.0.0` (deps já na imagem).
- [ ] **Step 2:** Adicionar comentário no compose: rebuild `docker compose build web` após mudança em `package-lock.json`.
- [ ] **Step 3:** `docker compose up -d web` — tempo até “VITE ready” deve cair drasticamente.
- [ ] **Step 4:** Commit em `fix/web-docker-start-without-npm-ci`.

---

### Task 1.3: Limites suaves de memória (dev)

**Files:**
- Modify: `docker-compose.yml`

- [ ] **Step 1:** Documentar limites sugeridos (comentários YAML ou `deploy.resources` se Swarm não for problema; no Docker Desktop v2 usar `mem_limit` onde suportado).
- [ ] **Step 2:** Valores iniciais sugeridos: `api` 2g, `web` 512m, `chromadb` 256m — ajustar conforme host.
- [ ] **Step 3:** Rodar E2E chat + sync; garantir que não OOM.
- [ ] **Step 4:** Commit em `chore/docker-compose-mem-limits-dev`.

---

## Fase 2 — Legado e superfície do repositório

### Objetivo

Uma UI, um loader de documentos, entrypoints canônicos documentados.

### Task 2.0: Matriz E2E Nuclo (gate antes do delete)

**Files:**
- Create: `docs/operations/nuclo_e2e_routes.md`

- [ ] **Step 1:** Listar cada `View` em `apps/web/src/nuclo/main.ts` (`paths` / `pages`).
- [ ] **Step 2:** Para cada rota, marcar: API usada (`nuclo/api.ts`), role (student/teacher), status (ok / gap).
- [ ] **Step 3:** Só prosseguir Task 2.1 se rotas críticas (login, dashboard, chat, sigaa-sync, analytics, admin) estiverem **ok**.

---

### Task 2.1: Arquivar frontend React morto

**Files:**
- Move: `apps/web/src/pages/**`, `apps/web/src/components/**`, `apps/web/src/App.tsx`, `apps/web/src/main.tsx`, `apps/web/src/hooks/**` (se só React)
- Para: `apps/web/src/_legacy/react/` **ou** delete se matriz 2.0 = 100% Nuclo
- Modify: `docs/operations/nuclo_e2e_routes.md` (nota de arquivo)

- [ ] **Step 1:** Confirmar `tsconfig.app.json` include continua só `src/nuclo`.
- [ ] **Step 2:** `npm run typecheck` e `npm test` em `apps/web`.
- [ ] **Step 3:** Remover `apps/web/src/lib/api.ts` se nenhum import em `nuclo/`.
- [ ] **Step 4:** Commit `chore/archive-legacy-react-ui`.

---

### Task 2.2: Remover Streamlit e `backend.py` legado

**Files:**
- Delete ou move: `apps/api/app.py`, `apps/api/backend.py`
- Grep: zero imports de `backend` no tree

- [ ] **Step 1:** `rg "backend\.py|from backend|import backend" apps/api`
- [ ] **Step 2:** Se vazio, delete; senão documentar último consumidor e migrar para `document_loader.py`.
- [ ] **Step 3:** `python -m pytest apps/api/test_document_loader_articles.py -q`
- [ ] **Step 4:** Commit `chore/remove-streamlit-and-backend-shim`.

---

### Task 2.3: Entrypoint único documentado

**Files:**
- Modify: `README.md`
- Keep: `run.py`, `server.py` (compat) — marcar **canônico** vs **compat**

- [ ] **Step 1:** Tabela no README: Docker → `app.main:app`; local WSL → `python run.py`; compat root → `server.py`.
- [ ] **Step 2:** Commit `docs/canonical-entrypoints`.

---

## Fase 3 — Eficiência runtime da API

### Task 3.1: Um único cache de embeddings

**Files:**
- Modify: `apps/api/app/services/innovation_service.py`
- Test: `apps/api/test_innovation_interventions.py` (ou criar teste mínimo de não duplicar modelo)

- [ ] **Step 1:** Substituir `SentenceTransformer(MODEL_NAME)` por `_load_embedding_model` de `app.core.vectorstore` com o mesmo `EMBEDDING_MODEL` do config (alinhar nome do modelo se diferir de `all-MiniLM-L6-v2` hardcoded).
- [ ] **Step 2:** Rodar pytest das intervenções.
- [ ] **Step 3:** Medir RAM do container `api` antes/depois de acionar rota de sugestões (se existir no E2E).
- [ ] **Step 4:** Commit `fix/shared-embedding-model-cache`.

---

### Task 3.2: Plano de slim da imagem API (pode ser 2 PRs)

**Files:**
- Modify: `apps/api/Dockerfile`
- Optional: `docker-compose.yml` service `sigaa-worker` (futuro)

**Interfaces:**
- Hot path chat/RAG não deve carregar Chromium no mesmo processo que embeddings (meta de arquitetura).

- [ ] **Step 1:** Inventariar uso de Chromium/Node (`sigaa_sync.js`, Puppeteer) — quem chama, quando.
- [ ] **Step 2:** PR A (rápida): multi-stage build — runtime slim, sem cache pip desnecessário; medir tamanho `docker images`.
- [ ] **Step 3:** PR B (opcional): extrair sync SIGAA para serviço/contêiner com Chromium; API fica Python-only.
- [ ] **Step 4:** Documentar em `docs/operations/docker_images.md`.

**Meta:** imagem API < 2 GB no médio prazo (hoje ~4.47 GB).

---

### Task 3.3: FastAPI lifespan (substituir `on_event`)

**Files:**
- Modify: `apps/api/app/main.py`
- Test: smoke `apps/api/test_import_compatibility.py`

- [ ] **Step 1:** Migrar startup (learning_store, token limits, preload embeddings) para `lifespan` async context manager.
- [ ] **Step 2:** Corrigir mojibake nos comentários/strings de log em `main.py` (pt-BR UTF-8).
- [ ] **Step 3:** pytest import + um teste de health.
- [ ] **Step 4:** Commit `refactor/fastapi-lifespan-startup`.

---

## Fase 4 — Clean code backend (incremental)

### Task 4.1: ADR limites analytics

**Files:**
- Create: `docs/architecture/analytics_service_boundaries.md`

- [ ] **Step 1:** Documentar: `analytics_service` = categorização/admin legado; `learning_analytics_service` = dashboard pedagógico V1; pontos de integração (`question_analysis_service`, rotas).
- [ ] **Step 2:** Lista de renomeações futuras (sem fazer rename nesta task se aumentar diff).
- [ ] **Step 3:** Commit `docs/analytics-boundaries`.

---

### Task 4.2: Extrair `learning_store` — fatia 1 (interações read)

**Files:**
- Create: `apps/api/app/stores/interactions.py` (ou `learning_store/interactions.py`)
- Modify: `apps/api/app/services/learning_store.py` — re-export para compat
- Modify: `apps/api/test_learning_store.py`

- [ ] **Step 1:** Escolher 5–8 funções de leitura mais usadas por `learning_analytics_service`.
- [ ] **Step 2:** Mover com imports estáveis; manter API pública `learning_store.foo` delegando.
- [ ] **Step 3:** pytest learning_store + pedagogical_analytics_routes.
- [ ] **Step 4:** Commit `refactor/learning-store-interactions-slice`.

**Nota:** Repetir fatias 4.2b (profiles), 4.2c (report cache) em PRs separadas.

---

### Task 4.3: Dividir `innovation_service.py`

**Files:**
- Create: `apps/api/app/services/innovation/indexing.py`, `rules.py`, `catalog.py`
- Modify: `innovation_service.py` → facade fino

- [ ] **Step 1:** Extrair FAISS + `_get_model` (pós Task 3.1) para `indexing.py`.
- [ ] **Step 2:** pytest intervenções.
- [ ] **Step 3:** Commit por extração; não mudar comportamento de detecção.

---

### Task 4.4: Nuclo — módulos de UI

**Files:**
- Create: `apps/web/src/nuclo/router.ts`, `shell.ts`, `chat-view.ts` (nomes ajustáveis)
- Modify: `apps/web/src/nuclo/main.ts`

- [ ] **Step 1:** Extrair `paths`, `go()`, `window.onpopstate` para `router.ts`.
- [ ] **Step 2:** typecheck + test nuclo client.
- [ ] **Step 3:** Commit `refactor/nuclo-router-split`.

---

## Fase 5 — Alinhamento produto e operação

### Task 5.1: ADR evidência cognitiva v1 implementado vs proposta

**Files:**
- Create: `docs/architecture/cognitive_evidence_implementation_status.md`
- Reference: `docs/architecture/cognitive_evidence_and_adaptive_mediation_proposal.md`

- [ ] **Step 1:** Tabela campo a campo: `evidence_sufficiency`, `interaction_semantics`, `learning_eligible`, consumidores analytics.
- [ ] **Step 2:** Backlog explícito: mediação adaptativa, reavaliação multi-turn, Out-of-Order DOK.
- [ ] **Step 3:** Commit `docs/cognitive-evidence-status`.

---

### Task 5.2: SIGAA — resiliência operacional (sem mudar UX ainda)

**Files:**
- Modify: `apps/api/app/main.py` / `sigaa_login_service.py` (só se necessário)
- Modify: `docs/operations/sigaa_sync.md`

- [ ] **Step 1:** Garantir que falha de sync em background não retorna 500 no login quando credenciais OK (separar erros).
- [ ] **Step 2:** Logs estruturados com `sync_job_id`, sem senha.
- [ ] **Step 3:** Teste existente ou novo para login dev vs SIGAA real mock.
- [ ] **Step 4:** Commit `fix/sigaa-sync-failure-isolation`.

---

### Task 5.3: Hardening compose para “não deployável por acidente”

**Files:**
- Modify: `docker-compose.yml` comentários
- Create: `docker-compose.prod.example.yml` (sem defaults fracos)

- [ ] **Step 1:** Documentar obrigatoriedade de `SECRET_KEY`, `ADMIN_PASSWORD` fora de dev.
- [ ] **Step 2:** Commit `docs/production-env-checklist`.

---

## Ordem recomendada de execução (sprints)

| Sprint | Tasks | Duração indicativa |
|--------|-------|--------------------|
| **S1** | 1.1, 1.2, 1.3 | 0,5–1 dia |
| **S2** | 2.0, 2.3 | 0,5 dia |
| **S3** | 2.1, 2.2 | 1 dia |
| **S4** | 3.1, 3.3 | 1 dia |
| **S5** | 4.1, 4.4 | 1 dia |
| **S6** | 3.2 PR A | 1–2 dias |
| **S7+** | 4.2, 4.3, 5.x | contínuo |

---

## Checklist E2E pós-merge (qualquer fase)

- [ ] `docker compose up -d` — web sobe sem `npm ci` longo (após S1).
- [ ] Login → dashboard carrega disciplinas.
- [ ] Nova conversa / chat responde.
- [ ] `npm run typecheck` em `apps/web`.
- [ ] `python -m pytest apps/api/test_import_compatibility.py apps/api/test_chat_learning_pipeline.py -q` (mínimo API).

---

## Métricas de sucesso

| Métrica | Baseline (nov/2026) | Meta |
|---------|---------------------|------|
| CPU idle `web` (docker stats) | ~8% com polling 300ms | < 3% sem polling ou < 5% com 1000ms |
| Tempo start `web` | inclui `npm ci` | < 5s até Vite ready |
| RAM `api` após chat | ~550 MiB | estável; sem +100 MiB ao abrir intervenções |
| Tamanho imagem `lumia-ufpb-api` | ~4.47 GB | < 2 GB (fase 3.2) |
| Arquivos fonte web “mortos” | ~76 React + 9 Nuclo | 0 React no tree ativo |

---

## O que ficou de fora deste plano (propositalmente)

- Benchmark científico gold / validação humana (continuar plano `2026-08-07-dok-benchmark-laboratory.md`).
- Implementação completa da mediação adaptativa (proposta cognitiva) — só ADR + fatias pequenas aqui.
- Migração React → Nuclo de features faltantes (descoberta na Task 2.0, não assumida).

---

## Referências internas

- Análise de eficiência (conversa 2026-11-20): container stats, legado React, `innovation_service` embeddings duplicados.
- `docs/reports/frontend_ux_subagents/05-consolidated-backlog.md` — mojibake e a11y (pode virar **Fase 6** frontend Nuclo).
- `docs/superpowers/plans/2026-07-25-architectural-consolidation-scientific-traceability.md` — não reabrir escopo já entregue.