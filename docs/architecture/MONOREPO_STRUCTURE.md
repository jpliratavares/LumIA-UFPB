# Monorepo Structure

## Objetivo

Separar claramente frontend, backend e ferramentas operacionais, mantendo o fluxo atual de desenvolvimento.

## Mapa

- `apps/api/app/routes`: camada HTTP (FastAPI)
- `apps/api/app/services`: casos de uso e regras aplicacionais
- `apps/api/app/core`: indexacao, chunking e vectorstore
- `apps/web/src/pages`: telas
- `tools/chroma`: operacao de dados de perguntas (backup, auditoria, limpeza e clusterizacao)
- [Pipeline DOK e aprendizagem](dok_learning_pipeline.md): persistencia SQLite, progressao cognitiva e metricas do chat

## Fluxo principal

1. Pergunta do aluno entra via `/chat/{id}/message`
2. Pergunta e salva em `lumia_questions` (Chroma)
3. Analytics consulta `lumia_questions` e gera top duvidas por cluster/frequencia
4. Scripts em `tools/chroma` permitem manutencao e analise offline

## Compatibilidade

- `run.py` e `server.py` na raiz continuam disponiveis
- backend real fica em `apps/api/app/main.py`
- frontend build usado pelo backend em `apps/web/dist`
