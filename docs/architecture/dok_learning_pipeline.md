# DOK Learning Pipeline

## SQLite Persistence

The learning store uses SQLite at `data/learning.sqlite3` by default. The path
can be changed with `LEARNING_DB_PATH`. The store is initialized on API startup
and uses JSON text columns for structured values such as subjects and analysis
results.

It contains four tables:

- `students`: one row per student identity. `profile_id` is the primary key
  and a stable UUID generated on first login; `student_id` is unique. The row
  also stores the SIGAA user id, display name, role, enrolled subjects, and
  timestamps.
- `student_interactions`: one row per persisted chat answer. `id` is the
  integer primary key and `interaction_id` is a unique UUID. `student_id` and
  `profile_id` identify the student, with `profile_id` linked to the parent
  `students.profile_id`. The row stores
  the question and answer, DOK level and confidence, theme, subject, model,
  LumIA version, timestamp, chat id, and pipeline `trace_id`.
- `student_learning_profiles`: the latest cognitive summary for a student.
  `id` is the integer primary key and `student_id` is unique; together with
  `profile_id`, these identify the current profile for that student, with
  `profile_id` linked to `students.profile_id`. The row stores the cognitive
  profile JSON, DOK distribution JSON, analysis version, model, LumIA version,
  and timestamps. It is a derived, rebuildable cache calculated from the
  student's `student_interactions` history; `student_interactions` is the
  source of truth for learning evidence.
- `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
  key and `trace_id` is unique. `student_id`, `chat_id`, and `subject` link the
  execution to its student and chat context by application convention. The
  row stores total and stage timing JSON, token metrics JSON, processing timing
  JSON, status, model, LumIA version, creation time, and nullable
  `interaction_id`. When an interaction was persisted, `interaction_id` is
  linked by foreign key to `student_interactions.interaction_id`; it remains
  `NULL` for failures that occur before interaction persistence.

SQLite foreign keys are enabled for every connection with `PRAGMA
foreign_keys = ON`. `students.profile_id` is the stable learning-domain parent
key. Database-enforced foreign keys link interaction and learning-profile rows
to that parent key, and link a present pipeline metric `interaction_id` to the
corresponding student interaction.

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
the user's RAG caches, and returns `profile_id` in the login response.

## Chat Pipeline

For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:

1. Generate a UUID `trace_id` and start timing the request.
2. Classify the prompt as `quick` or `rag` and classify the question's DOK
   level, confidence, and theme. DOK classification is LLM-first and is based
   on cognitive load. If the LLM is unavailable or returns invalid JSON, a
   conservative heuristic fallback is used; it is not a scientific classifier
   and returns low-confidence DOK 2 for ambiguous or moderate cases.
3. For `quick`, generate an answer without retrieval. For `rag`, ensure the
   subject index exists, retrieve relevant material, and generate an answer
   with that context.
4. Save non-quick questions to the existing `lumia_questions` ChromaDB
   collection used by analytics.
5. Ensure the student exists, persist the interaction in SQLite, analyze the
   student's historical interactions, and persist the updated cognitive
   profile and DOK distribution.
6. Persist pipeline metrics keyed by `trace_id`, including stage timings,
   processing timings, status, and token fields. The response returns the
   answer, retrieval hits when applicable, model, DOK metadata, theme, and
   `trace_id`.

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
and trace id as assistant-message metadata when available.

## Cognitive Progression V1

`cognitive_progression_v1` is deterministic and operates on a single
student's stored DOK interactions. It produces:

- a distribution for DOK 1 through DOK 4 with counts, percentages, and total;
- the dominant level, selecting the highest level on a count tie;
- a trend based on the final five interactions only, comparing the average DOK
  level in the first and second portions of that recent window: `upward` or
  `downward` when the difference is at least 0.5 in magnitude, otherwise
  `stable`;
- observations describing the dominant level and trend. Fewer than three
  interactions produce `insufficient_data` for the trend.

The result is stored in `student_learning_profiles` as JSON. This version does
not infer a clinical or diagnostic state and does not use an LLM for the
calculation. The cognitive progression prompt module is reserved for future
explanation workflows.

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
