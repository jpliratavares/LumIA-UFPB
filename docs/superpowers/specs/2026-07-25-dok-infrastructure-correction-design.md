# DOK Infrastructure Correction Design

## Goal

Correct the scientific and relational infrastructure introduced for DOK analytics without adding the active pedagogical intervention engine yet.

## Scope

This work updates the existing `feature/dok-persistence-progression` branch. It focuses on:

- DOK classification semantics.
- SQLite relational integrity.
- `StudentLearningProfile` semantics as derived cache.
- Documentation and tests that lock those contracts.

The intervention engine, out-of-order DOK intervention flow, and behavior-changing pedagogical motor are intentionally out of scope for this round.

## DOK Classification Architecture

The DOK classifier must be LLM-first when a Groq client is available. The LLM prompt is the scientific classifier and must classify by cognitive load, not by keyword matching.

The DOK prompt must explicitly evaluate:

- number of cognitive steps required;
- whether the answer is direct recall;
- whether the student must apply a known procedure;
- whether justification, evidence, or strategic reasoning is required;
- whether planning or synthesis is required;
- whether the task implies extended investigation.

The heuristic fallback is not a scientific classifier. It exists only to prevent the chat pipeline from breaking when the LLM is unavailable or returns invalid JSON.

Fallback policy:

- classify as DOK 1 only for extremely clear direct recall or definition questions;
- classify as DOK 4 only for extremely clear extended project, investigation, or multi-artifact planning requests;
- all ambiguous or moderate cases return DOK 2 with low confidence;
- fallback confidence must communicate uncertainty;
- fallback `source` remains `heuristic`.

The fallback must not promote questions to DOK 3 from verbs such as "justifique", "analise", or "avalie" alone.

## SQLite Relational Integrity

The learning store should stop linking the learning entities only by convention. SQLite foreign keys must be enabled for every connection with `PRAGMA foreign_keys = ON`.

Target logical relationships:

```text
students.profile_id
  -> student_interactions.profile_id
  -> student_learning_profiles.profile_id

student_interactions.interaction_id
  -> pipeline_metrics.interaction_id
```

`students.profile_id` is the primary conceptual identifier for the learning domain. `student_id` can remain as a unique external/application identifier for login compatibility.

Required schema behavior:

- `students.profile_id` is a primary key or otherwise database-enforced unique parent key.
- `student_interactions.profile_id` has a foreign key to `students.profile_id`.
- `student_learning_profiles.profile_id` has a foreign key to `students.profile_id`.
- `pipeline_metrics.interaction_id` is nullable because some pipeline executions fail before an interaction exists.
- when `pipeline_metrics.interaction_id` is present, it has a foreign key to `student_interactions.interaction_id`.
- helper functions must return and pass `interaction_id` so metrics can link to interactions when available.

For existing local databases, the initialization path should be safe and deterministic. If SQLite cannot add a constraint with `ALTER TABLE`, the service may create a v2 schema and migrate data where feasible, or rebuild empty test databases cleanly. Tests must cover the final schema behavior.

## StudentLearningProfile Semantics

`student_learning_profiles` stores derived analytics cache, not source-of-truth learning evidence.

The source of truth is `student_interactions`.

The profile row:

- stores the latest computed cognitive summary for fast reads;
- can be deleted and rebuilt from `student_interactions`;
- should not be the authoritative record for historical DOK evidence;
- must be documented as cache in code comments/docs and tests.

The existing analyzer can remain deterministic in this round. The important architectural correction is semantic and relational: analytics output is derived from interaction history.

## Pipeline Metrics

`pipeline_metrics` is largely correct. This round only changes it to link to `student_interactions.interaction_id` when an interaction has been successfully persisted.

Failed executions that occur before interaction persistence should continue to be stored with `interaction_id = NULL` and an appropriate failure status.

## Documentation

Update `docs/architecture/dok_learning_pipeline.md` so it reflects:

- DOK LLM-first architecture;
- conservative fallback semantics;
- database-enforced relationships;
- `StudentLearningProfile` as cache;
- `pipeline_metrics.interaction_id` relationship and nullable failure behavior.

## Testing

Tests must prove:

- fallback no longer behaves like a keyword-based DOK classifier;
- ambiguous fallback returns DOK 2 with low confidence;
- clear recall fallback returns DOK 1;
- clear extended-investigation fallback returns DOK 4;
- SQLite foreign keys reject orphan interactions, profiles, and linked metrics;
- metrics can still be stored without `interaction_id` for pre-interaction failures;
- metrics link to the real `interaction_id` after successful interaction persistence;
- learning profile can be rebuilt from interactions and should be treated as derived cache.

## Non-Goals

- No active pedagogical intervention engine.
- No out-of-order DOK interruption behavior.
- No UI redesign.
- No replacement of ChromaDB analytics.
