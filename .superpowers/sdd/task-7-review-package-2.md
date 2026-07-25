# Review Package Task 7 Re-review

## Base
2689f97

## Head
672ef05429df626b97be0561e113964b863415f2

## Commits
672ef05 docs: clarify dok pipeline schema relationships
e382af5 docs: document dok learning pipeline

## Stat
 docs/architecture/MONOREPO_STRUCTURE.md    |   1 +
 docs/architecture/dok_learning_pipeline.md | 111 +++++++++++++++++++++++++++++
 2 files changed, 112 insertions(+)

## Diff
diff --git a/docs/architecture/MONOREPO_STRUCTURE.md b/docs/architecture/MONOREPO_STRUCTURE.md
index bb00277..9068703 100644
--- a/docs/architecture/MONOREPO_STRUCTURE.md
+++ b/docs/architecture/MONOREPO_STRUCTURE.md
@@ -4,20 +4,21 @@
 
 Separar claramente frontend, backend e ferramentas operacionais, mantendo o fluxo atual de desenvolvimento.
 
 ## Mapa
 
 - `apps/api/app/routes`: camada HTTP (FastAPI)
 - `apps/api/app/services`: casos de uso e regras aplicacionais
 - `apps/api/app/core`: indexacao, chunking e vectorstore
 - `apps/web/src/pages`: telas
 - `tools/chroma`: operacao de dados de perguntas (backup, auditoria, limpeza e clusterizacao)
+- [Pipeline DOK e aprendizagem](dok_learning_pipeline.md): persistencia SQLite, progressao cognitiva e metricas do chat
 
 ## Fluxo principal
 
 1. Pergunta do aluno entra via `/chat/{id}/message`
 2. Pergunta e salva em `lumia_questions` (Chroma)
 3. Analytics consulta `lumia_questions` e gera top duvidas por cluster/frequencia
 4. Scripts em `tools/chroma` permitem manutencao e analise offline
 
 ## Compatibilidade
 
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
new file mode 100644
index 0000000..67be7bf
--- /dev/null
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -0,0 +1,111 @@
+# DOK Learning Pipeline
+
+## SQLite Persistence
+
+The learning store uses SQLite at `data/learning.sqlite3` by default. The path
+can be changed with `LEARNING_DB_PATH`. The store is initialized on API startup
+and uses JSON text columns for structured values such as subjects and analysis
+results.
+
+It contains four tables:
+
+- `students`: one row per student identity. `id` is the integer primary key;
+  `student_id` is unique; and `profile_id` is a unique, stable UUID generated
+  on first login. The row also stores the SIGAA user id, display name, role,
+  enrolled subjects, and timestamps.
+- `student_interactions`: one row per persisted chat answer. `id` is the
+  integer primary key and `interaction_id` is a unique UUID. `student_id` and
+  `profile_id` identify the student by application convention. The row stores
+  the question and answer, DOK level and confidence, theme, subject, model,
+  LumIA version, timestamp, chat id, and pipeline `trace_id`.
+- `student_learning_profiles`: the latest cognitive summary for a student.
+  `id` is the integer primary key and `student_id` is unique; together with
+  `profile_id`, these identify the current profile for that student. The row
+  stores the cognitive profile JSON, DOK distribution JSON, analysis version,
+  model, LumIA version, and timestamps. Its summary is calculated from the
+  student's `student_interactions` history.
+- `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
+  key and `trace_id` is unique. `student_id`, `chat_id`, and `subject` link the
+  execution to its student and chat context by application convention. The
+  row stores total and stage timing JSON, token metrics JSON, processing timing
+  JSON, status, model, LumIA version, and creation time.
+
+The schema does not declare SQLite `FOREIGN KEY` constraints. The links between
+`students`, `student_interactions`, `student_learning_profiles`, and
+`pipeline_metrics` are therefore application-level conventions maintained by
+the services and their shared identifiers, rather than database-enforced
+relationships.
+
+## SIGAA Login
+
+After SIGAA credentials are validated and courses are extracted, the login
+service creates or updates the local student record. First login generates a
+UUID `profile_id`; subsequent upserts for the same `student_id` preserve that
+value while refreshing the SIGAA id, name, role, and subjects. The login also
+creates normalized subject directories, writes `_enrolled.json`, invalidates
+the user's RAG caches, and returns `profile_id` in the login response.
+
+## Chat Pipeline
+
+For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:
+
+1. Generate a UUID `trace_id` and start timing the request.
+2. Classify the prompt as `quick` or `rag` and classify the question's DOK
+   level, confidence, and theme.
+3. For `quick`, generate an answer without retrieval. For `rag`, ensure the
+   subject index exists, retrieve relevant material, and generate an answer
+   with that context.
+4. Save non-quick questions to the existing `lumia_questions` ChromaDB
+   collection used by analytics.
+5. Ensure the student exists, persist the interaction in SQLite, analyze the
+   student's historical interactions, and persist the updated cognitive
+   profile and DOK distribution.
+6. Persist pipeline metrics keyed by `trace_id`, including stage timings,
+   processing timings, status, and token fields. The response returns the
+   answer, retrieval hits when applicable, model, DOK metadata, theme, and
+   `trace_id`.
+
+For a successfully persisted interaction, the same `trace_id` is returned in
+the API response and stored in both `student_interactions` and
+`pipeline_metrics`, linking the user-visible response to its learning record
+and execution metrics.
+
+The token fields are estimates calculated locally from text length by
+`_estimate_tokens`; they are not usage values reported by the LLM provider.
+They should therefore be used for approximate observability and budgeting,
+not as authoritative billing or provider-usage data. Metrics can also record
+`groq_error` or `persistence_error` status when those stages fail.
+
+The web chat stores and displays the returned DOK level, confidence, theme,
+and trace id as assistant-message metadata when available.
+
+## Cognitive Progression V1
+
+`cognitive_progression_v1` is deterministic and operates on a single
+student's stored DOK interactions. It produces:
+
+- a distribution for DOK 1 through DOK 4 with counts, percentages, and total;
+- the dominant level, selecting the highest level on a count tie;
+- a trend based on the average DOK level in the first and second portions of
+  the interaction history: `upward` or `downward` when the difference is at
+  least 0.5 in magnitude, otherwise `stable`;
+- observations describing the dominant level and trend. Fewer than three
+  interactions produce `insufficient_data` for the trend.
+
+The result is stored in `student_learning_profiles` as JSON. This version does
+not infer a clinical or diagnostic state and does not use an LLM for the
+calculation. The cognitive progression prompt module is reserved for future
+explanation workflows.
+
+## Operational Notes
+
+- `LEARNING_DB_PATH` overrides the default SQLite path. Relative paths resolve
+  from the project root.
+- `LUMIA_VERSION` defaults to `0.3.0` and is copied into interaction, profile,
+  and pipeline metric records for traceability.
+- ChromaDB remains the vector and question-analytics system. RAG document
+  collections are separate from the SQLite learning store, while
+  `lumia_questions` continues to receive non-quick questions for analytics,
+  clustering, backup, and maintenance. SQLite adds per-student learning and
+  pipeline observability; it does not replace the existing ChromaDB analytics
+  relationship.
