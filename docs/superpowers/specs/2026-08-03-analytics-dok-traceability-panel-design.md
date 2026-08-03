# Analytics DOK Traceability Panel Design

## Goal

Improve the Analytics panel so teachers can understand why each educational interaction was classified with its DOK level and which persisted data supported that classification.

## Scope

This change applies only to the teacher/admin Analytics experience. It does not change student chat messages, DOK classification rules, persisted DOK values, or the classifier prompt.

## Recommended Approach

Use the existing `question_evidence` data returned by the subject analytics endpoint and make the UI more explicit.

Each expanded item in `Perguntas analisadas` will show:

- the original student question;
- DOK level and confidence;
- theme, when available;
- classification source;
- classifier model;
- DOK prompt version;
- timestamp;
- student identification already available to the teacher;
- the persisted `dok_rationale` as the classification reasoning.

The UI will separate this information into two readable sections:

- `Linha de raciocinio da classificacao`: the persisted DOK rationale, or a clear unavailable-state when missing.
- `Dados usados na classificacao`: the concrete evidence fields used to audit the classification.

## Data Flow

The backend already exposes most of the required evidence through `LearningAnalyticsService._question_evidence`. The frontend type `QuestionEvidence` already includes the relevant fields.

Implementation should first verify the current contract with a failing test. If the backend already satisfies the contract, the backend change may be limited to adding an explicit test for the evidence fields. The primary behavior change is in `apps/web/src/components/analytics/QuestionEvidencePanel.tsx`.

## Error And Empty States

Missing optional metadata must not break the panel. The UI should render `Nao registrado` or equivalent fallback text for absent classifier model, prompt version, theme, or rationale.

If no question evidence exists, keep the current empty state.

## Testing

Backend tests should confirm that subject analytics exposes enough per-question evidence for DOK traceability.

Frontend tests are not currently present in this codebase. At minimum, run the frontend build/typecheck path available in the project after editing. If a lightweight component test setup exists, add a focused test for the expanded evidence rendering.
