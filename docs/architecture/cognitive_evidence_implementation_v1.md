# Cognitive Evidence and Contextual DOK — Implementation V1

**Status:** initial implementation merged directly into `main`; deployment, empirical validation, and model availability not verified.

## Implemented

- `cognitive_evidence_service.py`: conservative rule-based baseline for intention, sufficiency of evidence, rationale and suggested mediation strategy. It never equates a bare "resolva" with low mastery. It is an **initial heuristic**, not OpenJev or a statistically validated cognitive classifier.
- `question_analysis_service.py`: invokes the evidence baseline alongside DOK, records classification provenance in `pipeline_metrics.classifier_metadata_json`, and selects prior conversation context for DOK.
- `context_reranker.py`: optional `BAAI/bge-reranker-v2-m3` cross-encoder reranks up to 12 preceding user/assistant messages and selects 6; selection is ordered chronologically. On missing dependency/model/error, selects the last 6 messages instead.
- `dok_service.py` and `prompts/dok.py`: bounded prior context is included in DOK prompt with the current question; context does not count as demonstrated proficiency.
- `prompts/educational_answer.py`: educational response instructions prioritize analogous examples and feedback over immediate solutions, with adaptive guidance.
- `learning_analytics_service.py` + `QuestionEvidencePanel.tsx`: expose intent/sufficiency/rationale/strategy, context origin and size, recent evidence counts and filters. Legacy interactions show no evidence classification. Identifying student names/IDs have been removed from the **question evidence panel payload**, but **other analytics endpoints remain unchanged**.
- Added `test_cognitive_evidence_and_context.py`.

## Setup for the optional BGE model

The selector is **off by default**:

```bash
# In the Python runtime used by the API:
pip install sentence-transformers
# Configure environment:
export LUMIA_DOK_RERANKER_ENABLED=1
```

This downloads and initializes `BAAI/bge-reranker-v2-m3` on first contextual request and may require substantial memory. Ensure the environment supports PyTorch and access to the model weights. Set `LUMIA_DOK_RERANKER_ENABLED=0` to disable. The API records `dok_context_source` as `BAAI/bge-reranker-v2-m3`, `recent_history` or `recent_history_fallback`, enabling audit of real model usage **per interaction**. Do not report that BGE ran unless the metadata says so.

## Run tests

```bash
cd apps/api
python -m unittest test_cognitive_evidence_and_context
```

Use the project's existing test runner for integration tests. Tests were committed, **not executed in a checked-out runtime during this GitHub connector-only edit**.

## Boundaries and unfinished work

1. The new evidence assessment is **not yet a validated classifier**; replace or compare it through the separate scientific benchmark. No OpenJev integration was made.
2. `student_interactions.learning_eligible` and the legacy cognitive profile rebuild/distribution **have not been migrated** to use evidence sufficiency. This avoids silently redefining existing DOK eligibility. In particular, historical DOK statistics still include academically eligible solve requests; interpret them as demand distribution, not mastery.
3. `pedagogical_strategy` is available in provenance but **is not yet a per-message deterministic generation switch**. Response-level mediation is currently prompt-guided.
4. The frontend counters count **only the recent question-evidence sample returned by the endpoint (up to 30 per subject)**, not the full historical population.
5. BGE availability, GPU/CPU performance, calibration, benchmark results, authentication behavior, frontend build and end-to-end execution must be verified in the actual deployment.
6. Privacy audit of all teacher-facing API endpoints is still required; removal from one evidence payload does not satisfy global anonymization.
7. No classroom-outcome claim can be inferred from this implementation.

## Follow-up roadmap

- Formalize evidence annotation protocol and benchmark, then compare rules, OpenJev and other candidate classifiers.
- Decide and version **per-metric inclusion** rules; migrate persistent storage and rebuild analytical caches with reproducibility.
- Add safe, backend-enforced authorization and aggregation constraints for all teacher-facing analytics.
- Add backend configuration/health and observability for BGE model cold starts, compute cost and failures.
- Evaluate pedagogical mediation policies against solution leakage, independent learning and transfer.
