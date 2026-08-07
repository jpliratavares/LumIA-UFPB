# Analytics DOK Traceability Panel Design

## Goal

Improve the Analytics panel so teachers can understand why each educational interaction was classified with its DOK level, which persisted evidence supported that classification, and which persisted metadata produced it.

## Scope

This change applies only to the teacher/admin Analytics experience.

It does not:

- change student chat messages;
- change DOK classification rules;
- change persisted DOK values;
- change StudentInteractions;
- change StudentLearningProfile;
- change the classifier prompt;
- change Analytics calculations.

This task is strictly an observability and traceability improvement.

## Recommended Approach

Use the existing `question_evidence` data returned by the subject analytics endpoint and make the UI more explicit.

Each expanded item in `Perguntas analisadas` will show:

- original student question;
- DOK level;
- confidence;
- theme, when available;
- classification source;
- classifier model;
- LumIA version (when available);
- DOK methodology version (when available);
- DOK prompt version;
- timestamp;
- trace_id (when available);
- student identification already available to the teacher;
- the persisted `dok_rationale` as the classification justification.

The UI should separate this information into three readable sections:

- `Justificativa da Classificação`: the persisted `dok_rationale`, or a clear unavailable state when missing.
- `Evidências Persistidas`: the concrete persisted evidence available to audit the classification.
- `Metadados da Classificação`: model, versions, traceability metadata and timestamp.

The objective is to expose persisted evidence and classification metadata, not internal model reasoning.

## Data Flow

The backend already exposes most of the required evidence through `LearningAnalyticsService._question_evidence`.

The frontend type `QuestionEvidence` already includes most of the required fields.

Implementation should first verify the current contract with a failing test.

If the backend already satisfies the contract, backend changes should be limited to exposing any missing persisted metadata and adding explicit tests for the evidence contract.

The primary behavior change remains:

`apps/web/src/components/analytics/QuestionEvidencePanel.tsx`

Avoid introducing new persistence or duplicating existing services.

## Error And Empty States

Missing optional metadata must never break the panel.

Render:

`Não registrado`

for missing:

- classifier model;
- prompt version;
- methodology version;
- LumIA version;
- theme;
- trace_id;
- rationale.

If no persisted question evidence exists, keep the current empty state.

## Future Compatibility

The panel should remain compatible with future classification states without requiring structural changes.

Examples include:

- low confidence;
- insufficient context;
- inconclusive classification;
- compound questions.

These states are not part of this implementation.

## Testing

Backend tests should confirm that subject analytics exposes enough per-question evidence for DOK traceability.

Verify at least:

- DOK;
- confidence;
- classification source;
- persisted rationale;
- classifier model;
- prompt version;
- methodology version (when available);
- LumIA version (when available);
- trace_id (when available);
- timestamp.

Frontend tests are not currently present in this codebase.

At minimum:

- frontend build;
- frontend typecheck.

If a lightweight component test setup exists, add a focused test validating:

- Classification Summary;
- Classification Justification;
- Persisted Evidence;
- Classification Metadata;
- fallback rendering.

## Non-Goals

This task must not:

- modify the DOK classifier;
- modify Analytics algorithms;
- alter confidence calculations;
- change persisted values;
- expose internal model reasoning or chain-of-thought;
- introduce new inference logic.

## Expected Outcome

Teachers and administrators will be able to audit every DOK classification using persisted evidence and persisted metadata.

The interface will clearly distinguish:

- persisted evidence;
- classification justification;
- classification metadata.

This improves scientific traceability, reproducibility and observability without changing the existing classification pipeline.