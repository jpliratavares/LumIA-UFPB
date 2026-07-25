# DOK Learning Pipeline

## SQLite Persistence

The learning store uses SQLite at `data/learning.sqlite3` by default. The path
can be changed with `LEARNING_DB_PATH`. The store is initialized on API startup
and uses JSON text columns for structured values such as subjects and analysis
results.

It contains four tables. `profile_id` is the internal learning identity used by
the SQLite learning domain. Public `user_id`/RA values remain boundary
identifiers for authentication, SIGAA, filesystem/RAG partitioning, and token
limits.

- `students`: one row per student identity. `profile_id` is the primary key
  and a stable UUID generated on first login; `student_id` is unique. The row
  also stores the SIGAA user id, display name, role, enrolled subjects, and
  timestamps.
- `student_interactions`: one row per persisted chat answer. `id` is the
  integer primary key and `interaction_id` is a unique UUID. `student_id` and
  `profile_id` identify the student, with `profile_id` linked to the parent
  `students.profile_id`. The row stores the question and answer, DOK level,
  confidence, scientific provenance, interaction semantics, theme, subject,
  answer model, LumIA version, timestamp, chat id, and pipeline `trace_id`.
  DOK provenance includes `dok_source`, `dok_methodology_version`,
  `dok_prompt_version`, `dok_classifier_model`, and `dok_rationale`.
- `student_learning_profiles`: the latest cognitive summary cache for a student.
  `id` is the integer primary key and `student_id` is unique; together with
  `profile_id`, these identify the current profile for that student, with
  `profile_id` linked to `students.profile_id`. The row stores the cognitive
  profile JSON, DOK distribution JSON, analysis version, model, LumIA version,
  source interaction count, source interaction hash, computed time, and
  timestamps. It is a derived, rebuildable cache calculated only from academic
  and learning-eligible `student_interactions`; `student_interactions` is the
  source of truth for learning evidence.
- `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
  key and `trace_id` is unique. `student_id`, `profile_id`, `chat_id`, and
  `subject` link the execution to its student and chat context. The pipeline
  resolves or creates the student before writing metrics, so `profile_id` is
  required for every metric row. The row stores
  total timing JSON, token metrics JSON, processing timing JSON,
  `stage_statuses_json`, `classifier_metadata_json`, `analysis_metadata_json`,
  request status, model, LumIA version, creation time, and nullable
  `interaction_id`. When an interaction was persisted, `interaction_id` is
  linked by a composite foreign key to the matching
  `student_interactions(interaction_id, profile_id, student_id)` tuple; it
  remains `NULL` for failures that occur before interaction persistence.

SQLite foreign keys are enabled for every connection with `PRAGMA
foreign_keys = ON`. `students.profile_id` is the stable learning-domain parent
key. Database-enforced foreign keys link interaction and learning-profile rows
to that parent key, link metric rows to `students.profile_id`, and link a
present pipeline metric `interaction_id` to the corresponding student
interaction for the same `profile_id` and `student_id`. Composite identity
constraints prevent child rows from pairing a valid `profile_id` with the
wrong `student_id` or attaching a metric to another student's interaction.

The schema also enforces CHECK constraints for DOK level `1..4`, confidence
`0..1`, canonical DOK sources, student roles, metric statuses, interaction
types, learning eligibility, and non-negative source interaction counts.
Indexes support common reads by profile/timestamp, profile/type/timestamp,
profile metric creation time, metric interaction id, and trace id.

The file-backed learning store requests `PRAGMA journal_mode = WAL` and sets a
busy timeout for concurrent local access. When WAL is active, backups must
include `learning.sqlite3`, `learning.sqlite3-wal`, and `learning.sqlite3-shm`
as a consistent set. SQLite may use a different journal mode when WAL is not
available; in that case, back up the database according to that active mode.

## SIGAA Login

After SIGAA credentials are validated and courses are extracted, the login
service creates or updates the local student record. First login generates a
UUID `profile_id`; subsequent upserts for the same `student_id` preserve that
value while refreshing the SIGAA id, name, role, and subjects. The login also
creates normalized subject directories, writes `_enrolled.json`, invalidates
the user's RAG caches, and returns `profile_id` in the login response. The
normalized subjects are the values used by local directories, RAG, and the
student record.

## Chat Pipeline

For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:

1. The route validates path/dependency inputs and delegates to
   `ChatPipelineService`.
2. The pipeline generates a UUID `trace_id` and starts timing the request.
3. `QuestionAnalysisService` classifies the DOK, theme, prompt route, expanded
   query, and academic/operational interaction semantics. DOK classification is
   LLM-first and based on cognitive load. The persisted methodology version is
   `webb_dok_cognitive_load_v1`; the current prompt version is
   `dok_prompt_v1`.
4. If the LLM classifier is unavailable or returns invalid JSON, a conservative
   heuristic fallback is used. The fallback is not a scientific classifier: it
   returns DOK 1 only for unequivocal direct recall, otherwise low-confidence
   DOK 2. It never returns fallback DOK 3 or DOK 4.
5. For `quick`, generate an answer without retrieval. For `rag`, ensure the
   subject index exists, retrieve relevant material, and generate an answer
   with that context.
6. Save non-quick academic/learning-eligible questions to the existing
   `lumia_questions` ChromaDB collection used by analytics.
7. `LearningRecordingService` ensures the student profile exists, persists the
   interaction in SQLite, and rebuilds the profile only when the interaction is
   academic and learning-eligible. Operational interactions are persisted for
   traceability but do not feed the profile or DOK distribution.
8. `PipelineObserver` persists metrics keyed by `trace_id`, including timing,
   tokens, stage statuses, classifier metadata, analysis metadata, model,
   LumIA version, status, required `profile_id`, and `interaction_id` when
   available. The response returns the same public shape: answer, retrieval
   hits when applicable, model, DOK level/confidence, theme, and `trace_id`.

For a successfully persisted interaction, the same `trace_id` is returned in
the API response and stored in both `student_interactions` and
`pipeline_metrics`, linking the user-visible response to its learning record
and execution metrics.

The token fields are estimates calculated locally from text length by
`_estimate_tokens`; they are not usage values reported by the LLM provider.
They should therefore be used for approximate observability and budgeting,
not as authoritative billing or provider-usage data. Metrics can also record
`groq_error` or `persistence_error` status when those stages fail.

The web chat stores and displays the returned DOK level, confidence, theme,
and trace id as assistant-message metadata when available. Additional
scientific provenance stays server-side in SQLite.

## Cognitive Progression V1

`cognitive_progression_v1` is deterministic and operates on a single
student profile's persisted academic DOK interactions. It produces:

- a distribution for DOK 1 through DOK 4 with counts, percentages, and total;
- the dominant level, selecting the highest level on a count tie;
- a trend based on the final five interactions only, comparing the average DOK
  level in the first and second portions of that recent window: `upward` or
  `downward` when the difference is at least 0.5 in magnitude, otherwise
  `stable`;
- observations describing the dominant level and trend. Fewer than three
  interactions produce `insufficient_data` for the trend.

The result is stored in `student_learning_profiles` as JSON with the count and
stable hash of the source interactions. This allows the cache to be completely
recalculated from `student_interactions` and checked for stale inputs. This
version does not infer a clinical or diagnostic state and does not use an LLM
for the calculation. The cognitive progression prompt module is reserved for
future explanation workflows.

## Legacy Migration

Legacy databases are migrated forward in place. Rows without reliable DOK
provenance are marked explicitly with `dok_source = "legacy"`,
`dok_methodology_version = "legacy_unknown"`, `dok_prompt_version = NULL`,
`dok_classifier_model = NULL`, and
`dok_rationale = "legacy DOK provenance unavailable"`. Missing interaction
semantics default to academic and learning-eligible only for compatibility with
historical stored evidence; new chat records receive explicit semantic
classification before persistence.

Legacy pipeline metrics are migrated only when they can be tied
unambiguously to a known student by `student_id` or `profile_id`. Metrics with
no identity are dropped instead of being assigned to an arbitrary student.
Legacy `interaction_id` values are retained only when the referenced
interaction belongs to the same `profile_id` and `student_id`; otherwise the
metric is preserved without an interaction link.

## Operational Notes

- `LEARNING_DB_PATH` overrides the default SQLite path. Relative paths resolve
  from the project root.
- `LUMIA_VERSION` defaults to `0.3.0` and is copied into interaction, profile,
  and pipeline metric records for traceability.
- ChromaDB remains the vector and question-analytics system. RAG document
  collections are separate from the SQLite learning store, while
  `lumia_questions` continues to receive non-quick questions for analytics,
  clustering, backup, and maintenance. SQLite adds per-student learning and
  pipeline observability; it does not replace the existing ChromaDB analytics
  relationship.
