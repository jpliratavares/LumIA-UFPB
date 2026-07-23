# DOK Persistence and Cognitive Progression Design

## Goal

Implement the DOK framework, SQLite-backed student learning persistence, first-version cognitive progression analysis, prompt responsibility separation, conservative UX improvements, and architecture documentation for LumIA.

## Current Context

LumIA is a FastAPI backend plus Vite/React frontend monorepo. The current chat flow lives in `apps/api/app/routes/chat.py`, calls prompt classification and Groq response generation through `apps/api/app/services/llm_service.py`, persists chat history as JSON under `data/_chats`, and persists analytics questions in ChromaDB through `apps/api/app/services/questions_service.py`.

The SIGAA login flow lives in `apps/api/app/main.py` and `apps/api/app/services/sigaa_login_service.py`. Login currently validates credentials, extracts user name, role and courses, creates subject folders, writes `_enrolled.json`, invalidates RAG caches, and returns a JWT-backed `LoginResponse`.

## Decisions

- Add SQLite persistence for the new learning entities instead of extending ChromaDB or chat JSON files.
- Keep ChromaDB question persistence for existing professor analytics compatibility.
- Use SQL migrations implemented as idempotent `CREATE TABLE IF NOT EXISTS` statements, without adding an ORM.
- Preserve existing API behavior and add optional response fields where useful.
- Keep DOK classification deterministic in tests by providing a local fallback classifier.
- Keep UX/UI changes conservative in this sprint: surface new DOK/trace metadata and improve layout responsiveness without rewriting the product shell.

## Data Model

### `students`

Stores one row per authenticated SIGAA user.

- `id`: internal SQLite integer primary key.
- `student_id`: stable application user id, unique, derived from the login `user_id`.
- `sigaa_user_id`: SIGAA username or login id when available.
- `profile_id`: UUID generated on first login and never regenerated.
- `name`: SIGAA display name.
- `role`: `student` or `teacher`.
- `subjects_json`: JSON array with enrolled subjects returned by SIGAA.
- `created_at`: Unix timestamp.
- `updated_at`: Unix timestamp.

### `student_interactions`

Stores each processed student question with classification and response metadata.

- `id`: SQLite integer primary key.
- `interaction_id`: UUID.
- `student_id`: foreign key style reference to `students.student_id`.
- `profile_id`: copied from `students.profile_id` for direct profile queries.
- `chat_id`: chat id.
- `question`: original student question.
- `answer`: answer returned to the student.
- `dok_level`: integer from 1 to 4.
- `dok_confidence`: float from 0.0 to 1.0.
- `theme`: short topic/category.
- `subject`: discipline.
- `timestamp`: Unix timestamp.
- `model`: answer model used by the pipeline.
- `lumia_version`: FastAPI app version or configured LumIA version.
- `trace_id`: request/pipeline trace id.

### `student_learning_profiles`

Stores the latest cognitive profile analysis for each student profile.

- `id`: SQLite integer primary key.
- `student_id`: application user id.
- `profile_id`: profile UUID.
- `cognitive_profile_json`: JSON object with observations.
- `dok_distribution_json`: JSON object with DOK counts and percentages.
- `analysis_version`: version string, starting with `cognitive_progression_v1`.
- `model`: model or analyzer that produced the profile.
- `lumia_version`: LumIA version.
- `created_at`: Unix timestamp.
- `updated_at`: Unix timestamp.

### `pipeline_metrics`

Stores timing and execution metrics for each chat pipeline execution.

- `id`: SQLite integer primary key.
- `trace_id`: UUID trace id, unique.
- `student_id`: application user id.
- `chat_id`: chat id.
- `subject`: discipline.
- `pipeline_times_json`: JSON object keyed by stage.
- `tokens_json`: JSON object with estimated prompt/context/answer tokens.
- `processing_times_json`: JSON object for additional processing measurements.
- `status`: `success`, `error`, or a specific terminal status such as `groq_error`.
- `model`: answer model used by the pipeline.
- `lumia_version`: LumIA version.
- `created_at`: Unix timestamp.

## DOK Classifier

Create a dedicated DOK service that returns:

```python
@dataclass(frozen=True)
class DOKClassification:
    level: int
    confidence: float
    rationale: str
    source: str
```

The classifier will prefer a Groq JSON prompt when available and fall back to local heuristics when Groq is disabled or errors. The fallback uses verbs and intent patterns:

- DOK 1: recall, define, identify, list, "o que e".
- DOK 2: explain, compare, summarize, apply a routine concept.
- DOK 3: justify, analyze, evaluate, solve multi-step reasoning.
- DOK 4: design, investigate, synthesize over extended work.

Confidence is deterministic in fallback mode and clamped to `0.0..1.0`.

## Prompt Architecture

Split prompt responsibilities into dedicated modules:

- `apps/api/app/prompts/dok.py`: DOK classification prompt and JSON contract.
- `apps/api/app/prompts/educational_answer.py`: quick and RAG educational answer prompts.
- `apps/api/app/prompts/analytics.py`: topic extraction and analytics prompts.
- `apps/api/app/prompts/cognitive_progression.py`: cognitive progression observation prompt templates for future LLM-backed analysis.

Existing behavior in `llm_service.py` remains the integration point, but prompt text should move out of the service into these modules.

## Chat Pipeline Flow

For each student message:

1. Generate a `trace_id`.
2. Load or create student record if missing.
3. Append the user message to chat history as today.
4. Classify prompt as `quick` or `rag`.
5. Classify DOK.
6. Run quick response or RAG indexing/search/answer path.
7. Persist existing analytics question for non-quick prompts.
8. Persist `student_interactions`.
9. Run cognitive progression analyzer v1 against historical interactions.
10. Persist latest `student_learning_profiles`.
11. Persist `pipeline_metrics`, including failed terminal states.
12. Return the existing answer shape plus optional `dok_level`, `dok_confidence`, `theme`, and `trace_id`.

## Cognitive Progression Analyzer V1

The first analyzer is deterministic and based on historical DOK classifications for a single student.

It computes:

- total interaction count.
- DOK distribution by count and percentage.
- dominant DOK level.
- recent trend from the last five interactions.
- basic observations in Portuguese.
- analysis timestamp.

The analyzer persists a JSON object in `student_learning_profiles.cognitive_profile_json` and the DOK distribution separately in `dok_distribution_json`.

## UX/UI Scope

Preserve all current functionality and avoid a broad redesign. The sprint UI work should:

- Show DOK level/confidence and trace id subtly in assistant message metadata when returned by the API.
- Keep the chat layout usable on mobile and desktop.
- Improve scanability in analytics by adding DOK distribution where available, without removing existing charts.
- Avoid large marketing-style sections or decorative redesigns.

## Documentation

Update architecture documentation to cover:

- SQLite persistence and table structure.
- SIGAA first-login student creation.
- DOK classification flow.
- Cognitive progression pipeline.
- Pipeline metrics and trace id lifecycle.

## Testing Strategy

Use TDD for production behavior:

- Unit tests for local DOK classification.
- Unit tests for SQLite migrations and persistence functions.
- Unit tests for SIGAA login creating or updating students.
- Unit tests for cognitive progression analyzer v1.
- Route-level tests or focused service tests for interaction and metrics persistence.
- Frontend build verification for TypeScript regressions.

Baseline observed before implementation:

- `npm --prefix apps/web run build`: passes.
- `npm --prefix apps/api test`: passes.
- `python -m pytest apps/api -q`: 41 passed, 1 skipped, 3 failed in pre-existing SIGAA tests expecting subject names with spaces while current implementation persists normalized names with underscores.

## Out of Scope

- Replacing ChromaDB analytics.
- Full ORM introduction.
- Full UI redesign.
- LLM-only cognitive profile generation.
- Historical backfill for old ChromaDB-only questions.
