# Pedagogical-scope benchmark — v2.0.0

Separate from the existing DOK benchmark. This evaluates whether the lab's real objective reviewer offers the appropriate candidate questions. It does **not** evaluate DOK classification, retrieval, question generation, learning gains or student competence.

## Data partitions and provenance

- `regression.json`: three cases, three candidate decisions. The original observed function/method question is evaluated alone under two different objectives; the direct definition is now a separate positive control.
- `pilot.json`: 38 scenarios, 42 candidate decisions, ten disciplines, ten strict objective contrast pairs and 18 separate control scenarios (ten direct-definition controls plus eight original controls). All sources are synthetic; labels remain assistant-authored and provisional, **not independently human-validated gold labels**. The dataset does not establish generalization on its own.

The v1.0.0 benchmark exposed a confound: contrast pairs held the shared question and sources constant but presented two candidates for the introductory objective and one for the expanded objective. Historical v1.0.0 (commit `96a08e37fd9c207d1703fdcb5a2142d08c7644e0`) remains available in Git. Its exploratory metrics are not an isolated estimate of the objective effect. V2.0.0 makes each contrast pair's complete reviewer payload identical (subject, sources and ordered candidate inputs including metadata), except for the top-level learning objective. The direct question is moved into an independent control; the candidate-level labels are unchanged. A validation rule rejects unequal candidate sets, inconsistent evidence and changes to non-scope labels within pairs. The extra reviewer calls change the case-level denominator. Compare reviewer versions using the **same** dataset version.

Each case has a unique ID, subject, original learning objective, independently supplied sources, candidate inputs and expected objective coverage. Each candidate has an ID, the real candidate input, three expected Boolean dimensions and an annotation rationale. No annotation or expected output is sent to the reviewer. The runner derives the expected approval from the three labels and objective coverage. It treats unsupported objectives, supported objectives with no approved question, and technical errors as distinct outcomes.

## Label protocol

For each question, evaluate independently:

1. **Semantic relevance** — Does it directly address the concept or task in the original objective?
2. **Documentary support** — Does the cited passage substantively support all parts of the question? Literal quote presence is required for every fixture, but is not enough to establish substantive support.
3. **Pedagogical scope** — Does the entire task fit the stated objective without requiring an additional concept or operation? A simple explanation, definition or illustration may be in scope for an introductory goal; comparison, design, calculations and complex applications can be valid when requested. Do not treat DOK or question length as a proxy for this dimension.

The same candidate should change verdict where only the top-level objective is deliberately narrowed or expanded. A contrast group requires two distinct objectives, identical full ordered candidate inputs, unchanged documentary and semantic labels, supported objectives and at least one expected scope-driven decision flip. Both positive and negative decisions must be supported by the labels, not artificial rules tied to disciplines.

Before formal evaluation: have human reviewers annotate the cases without inspecting model outputs (and preferably without seeing the provisional labels). Record agreement and resolve disagreements, including any ambiguous objectives or passages. Revise or exclude ambiguous fixtures; save a new version and its annotation record. Set `label_status` to `human_validated` only after the entire dataset has been reviewed. If these cases are subsequently used to tune the prompt, reserve a separately authored and validated evaluation set that remains unseen during tuning.

## Run from the repository root

The fixture directory is under `apps/api` so it already exists in the development API container through its existing source mount. No upload or container change is needed.

Validate files offline, without calling the model:

```sh
docker compose exec -w /app/apps/api api python -m pedagogical_scope_benchmark --validate-only
```

Run the corrected live regression (two isolated contrast conditions and a separate direct positive control):

```sh
docker compose exec -w /app/apps/api -e LUMIA_RUN_LIVE_GROQ_TEST=1 api python -m unittest -v test_lab_objective_live
```

Run the provisional pilot explicitly (38 reviewer calls per repetition before provider/structured-output retries):

```sh
docker compose exec -w /app/apps/api api python -m pedagogical_scope_benchmark --allow-provisional --output benchmarks/pedagogical_scope/pilot-v2-run-v4-01.json
```

Use `--repetitions N` to repeat; `--delay SECONDS` adjusts the minimum wait between requests. The runner calls sequentially, not in parallel. Rate limits or other provider errors remain technical failures, not negative decisions. Use a new output filename for each run. Reports include exact dataset SHA-256, protocol, configured model, per-case results, confusion matrix, scope-only false-accept rate, contrast group accuracy and technical error counts. Accuracy includes only resolved candidate decisions, while unresolved candidate counts are explicitly exposed. Case exact matches also check the abstention reason. The returned approved candidate set is scored, **not** the model's internal accuracy on each of the three Boolean judgments. The expected-dimension labels enable analysis by error category.

There are no corpus or student/session writes. Only the explicitly specified report file is created. The benchmark exits nonzero for mismatches or technical errors; an expected baseline failure is useful experimental evidence.
