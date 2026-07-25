# LumIA Architectural Consolidation and Scientific Traceability Design

## Goal

Consolidate LumIA's learning architecture after the DOK, SQLite persistence, and Cognitive Progression Analyzer V1 work. This refactor must not change public APIs or visible user behavior. It improves relational integrity, methodological traceability, profile-centered identity, cognitive evidence quality, and pipeline modularity.

## Non-Goals

- Do not implement Out-of-Order DOK interventions.
- Do not implement Semantic Recurrence.
- Do not implement the Pedagogical Intervention Engine.
- Do not redesign the UI.
- Do not change public HTTP request or response schemas.
- Do not remove existing tests.

## Development Organization

Work is split into offices. Offices may run in parallel only when their write sets do not overlap. Shared files such as `apps/api/app/services/learning_store.py` and `apps/api/app/routes/chat.py` require sequential integration gates.

### Office 1: Data Integrity

Owns SQLite schema, migration, indexes, constraints, and connection pragmas.

Responsibilities:

- Keep `students.profile_id` as the permanent LumIA learning identity.
- Ensure every learning-domain child row is linked through `profile_id`.
- Prevent orphan records with database-enforced foreign keys.
- Prevent identity mismatches between `profile_id` and institutional/user identifiers.
- Add database `CHECK` constraints for:
  - `dok_level BETWEEN 1 AND 4`;
  - `dok_confidence >= 0 AND dok_confidence <= 1`;
  - canonical metric statuses;
  - canonical interaction types;
  - canonical student roles where applicable.
- Add indexes for frequent reads:
  - `student_interactions(profile_id, interaction_type, timestamp, id)`;
  - `student_interactions(profile_id, timestamp)`;
  - `student_learning_profiles(profile_id)`;
  - `pipeline_metrics(profile_id, created_at)`;
  - `pipeline_metrics(interaction_id)`;
  - `pipeline_metrics(trace_id)`.
- Enable `PRAGMA foreign_keys = ON` for every connection.
- Evaluate and, if stable on local SQLite files, enable `PRAGMA journal_mode = WAL` and `PRAGMA busy_timeout`.
- Rebuild legacy schemas deterministically and run `PRAGMA foreign_key_check` before considering migration complete.

WAL policy:

- Enable WAL for the local file-backed learning store by default.
- Keep the code tolerant if SQLite returns a different journal mode.
- Document that backups must include `learning.sqlite3`, `learning.sqlite3-wal`, and `learning.sqlite3-shm` when WAL is active.
- Tests should assert that the configured connection attempts WAL and always sets `foreign_keys` and `busy_timeout`.

## Office 2: Identity and Profile

Owns identity boundaries and profile lookup contracts.

Responsibilities:

- Treat public `user_id`/RA as external or institutional identity.
- Resolve `profile_id` server-side after authentication.
- Never trust a client-provided `profile_id`.
- Keep public route paths, JWT subject, filesystem/RAG partitioning, token limits, and SIGAA sync keyed by public `user_id`.
- Use `profile_id` internally for learning evidence, learning profile cache, and linked observability.

Required internal helpers:

```python
get_student_by_user_id(user_id: str) -> dict | None
get_student_by_profile_id(profile_id: str) -> dict | None
resolve_profile_id(user_id: str) -> str | None
ensure_student_for_user(user_id: str, subjects: list[str]) -> dict
```

Learning-domain helpers must accept `profile_id` as their primary selector. Compatibility wrappers may accept `student_id` only at public boundaries and must resolve it immediately.

## Office 3: DOK Scientific Traceability

Owns DOK classification metadata, prompt versioning, fallback policy, and persistence.

Responsibilities:

- Preserve the LLM-first classifier path.
- Persist scientific provenance for every stored DOK classification:
  - `dok_source`;
  - `dok_methodology_version`;
  - `dok_prompt_version`;
  - `dok_classifier_model`;
  - `dok_rationale`.
- Keep the answer generation model separate from the DOK classifier model.
- Add immutable constants:
  - `DOK_METHODOLOGY_VERSION = "webb_dok_cognitive_load_v1"`;
  - `DOK_PROMPT_VERSION = "dok_prompt_v1"`.
- Add a DOK classifier model contract. If no dedicated DOK model configuration exists, persist the effective shared Groq model.
- Migrated historical rows must use explicit legacy provenance:
  - `dok_source = "legacy"`;
  - `dok_methodology_version = "legacy_unknown"`;
  - `dok_prompt_version = NULL`;
  - `dok_classifier_model = NULL`;
  - `dok_rationale = "legacy DOK provenance unavailable"`.

Fallback policy:

- The fallback is not a scientific classifier.
- The fallback exists only to prevent pipeline failure when the LLM is unavailable or returns invalid output.
- The fallback may return DOK 1 only for unequivocal short direct recall.
- The fallback must return DOK 2 with low confidence for ambiguous, compound, procedural, justificatory, comparative, planning, or multi-step prompts.
- The fallback must not return DOK 3 or DOK 4.
- Fallback confidence must remain low or moderate:
  - DOK 1 fallback confidence: `0.6`;
  - DOK 2 fallback confidence: `0.35`.

## Office 4: Interaction Semantics

Owns the separation between academic and operational interactions.

Responsibilities:

- Introduce internal interaction semantics without changing public chat response behavior.
- Persist every learning-store interaction with:
  - `interaction_type = "academic" | "operational"`;
  - `interaction_type_confidence`;
  - `interaction_type_reason`;
  - `learning_eligible`.
- Only `learning_eligible = 1` interactions may feed:
  - `StudentLearningProfile`;
  - DOK distribution;
  - Cognitive Progression Analyzer V1.
- Operational messages must still be allowed to receive normal chat responses and pipeline metrics.
- `quick`/`rag` remains an answer-routing classification and must not be used as the academic/operational classifier.

Conservative semantics policy:

- Academic only when the message is clearly about subject content, an exercise, explanation, academic reasoning, or a subject-contextual follow-up.
- Operational for greetings, thanks, identity/capability questions, account/token/UI requests, upload/material/access logistics, schedule logistics, and off-topic requests.
- Ambiguous cases default to operational and `learning_eligible = 0`.

## Office 5: Cognitive Profile and Rebuild

Owns profile recalculation and evidence semantics.

Responsibilities:

- Treat `student_interactions` as the source of truth.
- Treat `student_learning_profiles` as a derived cache only.
- Rebuild profiles exclusively from persisted academic interactions selected by `profile_id`.
- Ensure profile rebuild is complete and deterministic for the same persisted evidence.
- Keep volatile metadata such as `computed_at` separate from deterministic cognitive payload when possible.
- Persist cache metadata:
  - `analysis_version`;
  - `source_interaction_count`;
  - `source_interaction_hash`;
  - `computed_at`;
  - `model`;
  - `lumia_version`.
- No critical inference may exist only in process memory.

If synchronous cache rebuild fails after an interaction is persisted, the system must preserve the interaction and record durable observability indicating the profile cache is stale or rebuild failed.

## Office 6: Pipeline Architecture

Owns reducing route responsibilities while preserving visible behavior.

Responsibilities:

- Keep `POST /chat/{chat_id}/message` request and response unchanged.
- Extract internal services so the route becomes an adapter.
- Preserve current order and failure semantics unless explicitly covered by tests.

Target internal modules:

```text
app/services/chat_pipeline.py
app/services/question_analysis_service.py
app/services/learning_recording_service.py
app/services/pipeline_observer.py
```

Target responsibilities:

- `ChatPipelineService`: orchestrates a message request and returns the existing response data.
- `QuestionAnalysisService`: computes DOK, theme, prompt route, interaction semantics, and classifier metadata.
- `LearningRecordingService`: persists academic/operational interaction evidence, rebuilds profile when eligible, and reports granular persistence/profile statuses.
- `PipelineObserver`: owns metrics payload construction and persistence.

## Office 7: Observability

Owns traceability across classification, persistence, analytics, and analysis.

Responsibilities:

- Ensure `trace_id` links response, interaction, metrics, classifier metadata, and learning profile rebuild attempt.
- Persist stage timings for:
  - DOK classification;
  - interaction semantic classification;
  - prompt classification;
  - theme classification;
  - indexing;
  - search;
  - answer generation;
  - Chroma analytics write;
  - student/profile resolution;
  - interaction persistence;
  - profile rebuild;
  - metric persistence.
- Persist granular statuses:
  - request outcome;
  - DOK classification status;
  - interaction semantic status;
  - prompt classification status;
  - retrieval/index/search status;
  - answer generation status;
  - analytics persistence status;
  - learning interaction persistence status;
  - learning profile rebuild status;
  - metric persistence status where possible.
- Persist model and version metadata:
  - answer model;
  - DOK classifier model;
  - DOK methodology version;
  - DOK prompt version;
  - cognitive analysis version;
  - LumIA version.

Metrics must not duplicate raw question and answer text.

## Data Model Target

Conceptual relationships:

```text
students.profile_id
  -> student_interactions.profile_id
  -> student_learning_profiles.profile_id

student_interactions.interaction_id
  -> pipeline_metrics.interaction_id
```

`pipeline_metrics.profile_id` must be nullable for failures before student/profile resolution. When present, it must reference `students.profile_id`.

`pipeline_metrics.interaction_id` must remain nullable for failures before interaction persistence. When present, it must reference `student_interactions.interaction_id`.

## Compatibility

- Public APIs remain unchanged.
- Existing clients continue sending and receiving `user_id`/current auth identifiers.
- SIGAA integration continues to use institutional identifiers at the boundary.
- Existing local SQLite databases must migrate forward without manual deletion.
- Legacy rows without reliable provenance must be marked explicitly as legacy or ineligible instead of fabricating scientific metadata.

## Testing Strategy

Every office must follow TDD:

- write a failing test first;
- verify the failure;
- implement the minimal change;
- run focused tests;
- commit;
- pass task review before dependent offices integrate.

Required test categories:

- SQLite FK, CHECK, index, WAL, and migration tests.
- Identity mismatch prevention tests.
- Profile-id lookup and profile-scoped read/write tests.
- DOK provenance round-trip and legacy migration tests.
- Conservative fallback tests proving no DOK 3/4 fallback.
- Academic/operational semantic classification tests.
- Profile rebuild tests proving operational interactions are excluded.
- Chat integration tests proving public response shape remains unchanged.
- Observability tests proving trace and stage metadata are persisted.

## Execution Order

1. Finalize data contracts and schema versioning.
2. Implement Office 1 and Office 2 together as the foundation.
3. Implement Office 3 DOK provenance and fallback policy.
4. Implement Office 4 interaction semantics.
5. Implement Office 5 profile rebuild over academic `profile_id` evidence.
6. Implement Office 7 observability fields and stage statuses.
7. Implement Office 6 pipeline extraction after contracts stabilize.
8. Run final whole-branch review and full verification.

## Acceptance Criteria

- The database rejects orphan and identity-mismatched learning records.
- Internal learning evidence and profile cache are keyed by `profile_id`.
- DOK classification is reproducible from persisted provenance.
- Fallback DOK is conservative and never substitutes for the LLM classifier.
- Operational interactions do not affect cognitive profiles or DOK distributions.
- Cognitive profiles can be rebuilt from persisted academic evidence only.
- The chat API and visible behavior remain unchanged.
- Pipeline metrics provide enough traceability to audit classification, persistence, and analysis outcomes.
- Documentation reflects the final schema, data flow, DOK methodology flow, and cognitive progression pipeline.
