# Guided tutoring MVP — engineering handoff

This implementation introduces a teacher-authored, subject-scoped guided entry into the existing LumIA chat. It deliberately does not establish a new DOK methodology, task hierarchy, assessment rubric, or intrinsic-interest score.

## Workflow
- A teacher opens Analytics, selects the assigned SIGAA class, and publishes a reviewed question, a material reference, and optionally a follow-up prompt. Publishing does not verify the actual document or confer pedagogical validation; the teacher owns those decisions. Deactivation prevents new selections and retains historical evidence.
- A student chooses an enrolled subject. The server records an attempt, returning that subject's active questions. The student selects one or opens free chat. The selected question is answered by the existing chat/RAG pipeline. Curated selections are tagged as such in pipeline metadata and excluded from the student's learning records and question analytics.
- After the answer, the student can self-report resolution, opt into free chat, submit the optional follow-up privately, or skip it. An absent response is recorded as a missing response, never assigned a DOK level. Submitted responses are ungraded and awaiting methodological review. Guided chats recover their feedback and follow-up status when reopened.
- Free chat remains usable even when telemetry is unavailable, with a visible error when recording fails.

## Persistence
The automatically initialized SQLite database is `DATA_DIR/guided.sqlite3` (add this file to the existing persistent data volume and backup policy). Three tables store immutable question definitions, attempts, and timestamped events. User IDs and optional assessment responses are private; no teacher endpoint returns them. The server checks attempt ownership, classroom membership at selection, event order, and mutually exclusive outcomes; duplicate events are idempotent. The existing learning database schema is unchanged.

## Indicators
The 7/30/90-day report cohorts attempts by **start time**, not event time. An offer is an attempt with at least one published question. Selection rate is selections / offers. Optional activity completion is submissions / activity offers; skipped and unanswered are separate, and together indicate insufficient follow-up evidence. Participants with 2+ sessions are a repeat-session count, not longitudinal retention. Resolution is self-reported. These are behavioral proxies, not measures of intrinsic interest or demonstrated cognitive proficiency.

Public teacher reports and JSON exports contain aggregate evidence counts, not student histories, IDs, raw questions or answers. Section-scoped analytics exclude legacy records with absent class identifiers rather than attributing them to an arbitrary class. Small cohorts can still permit indirect inference: choose a disclosure threshold and retention/consent policy before a real research study. The existing topic-classification and pedagogy pipeline remains unchanged.

## Validation
Focused tests (from apps/api with dependencies installed):
```sh
USE_CHROMADB=false python -m pytest -q test_guided_mvp.py test_security_permissions.py test_pedagogical_analytics_routes.py test_learning_analytics_service.py test_chat_learning_pipeline.py test_professor_subject_scope.py test_subject_resolver.py
```
Frontend: `npm run build && npm test` from apps/web.

The wider regression suite additionally exposes a pre-existing semantic-classification conflict (an operational access request containing an academic verb is classified as academic); this research rule was deliberately not changed.

The browser workflow was exercised against a local API with temporary data, instructor/student JWTs, real SQLite and a deterministic answer/indexing fixture. Live SIGAA, production storage, model accuracy and live LLM/RAG retrieval still require verification. Follow-up scoring, adaptive difficulty, automatic question generation, longitudinal retention definition, privacy thresholds and research-consent policy remain research-owner decisions.
