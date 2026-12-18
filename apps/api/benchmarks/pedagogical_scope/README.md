# Pedagogical-scope benchmark — v1.0.0

Separate from the existing DOK benchmark. This evaluates whether the lab's real objective reviewer offers the appropriate candidate questions. It does **not** evaluate DOK classification, retrieval, question generation, learning gains or student competence.

## Data partitions and provenance

- `regression.json`: two cases, three candidate decisions, the developer-agreed observed function/method failure and its positive contrast. The exact original objective, questions, source, candidate metadata and expected offered questions were migrated from the original regression test at commit `788708d390385ba7812ee6e16f5a3a88152dcfcc`. The passages are synthetic.
- `pilot.json`: 28 previously untested scenarios, 42 candidate decisions, ten disciplines and ten objective contrast pairs, plus eight control scenarios. All are synthetic, assistant-authored provisional labels, **not independently human-validated gold labels**. The pilot was not used to alter the v4 reviewer. Its authorship and relationship to the known criteria mean it cannot by itself establish generalization or an independent held-out evaluation.

Each case has a unique ID, subject, original learning objective, independently supplied sources, candidate inputs and expected objective coverage. Each candidate has an ID, the real candidate input, three expected Boolean dimensions and an annotation rationale. No annotation or expected output is sent to the reviewer. The runner derives the expected approval from the three labels and objective coverage. It treats unsupported objectives, supported objectives with no approved question, and technical errors as distinct outcomes.

## Label protocol

For each question, evaluate independently:

1. **Semantic relevance** — Does it directly address the concept or task in the original objective?
2. **Documentary support** — Does the cited passage substantively support all parts of the question? Literal quote presence is required for every fixture, but is not enough to establish substantive support.
3. **Pedagogical scope** — Does the entire task fit the stated objective without requiring an additional concept or operation? A simple explanation, definition or illustration may be in scope for an introductory goal; comparison, design, calculations and complex applications can be valid when requested. Do not treat DOK or question length as a proxy for this dimension.

The same candidate should change verdict where only the objective is deliberately narrowed or expanded. Both positive and negative decisions must be supported by the labels, not artificial rules tied to disciplines.

Before formal evaluation: have human reviewers annotate the cases without inspecting model outputs (and preferably without seeing the provisional labels). Record agreement and resolve disagreements, including any ambiguous objectives or passages. Revise or exclude ambiguous fixtures; save a new version and its annotation record. Set `label_status` to `human_validated` only after the entire dataset has been reviewed. If these cases are subsequently used to tune the prompt, reserve a separately authored and validated evaluation set that remains unseen during tuning.

## Run from the repository root

The fixture directory is under `apps/api` so it already exists in the development API container through its existing source mount. No upload or container change is needed.

Validate files offline, without calling the model:

```sh
docker compose exec -w /app/apps/api api python -m pedagogical_scope_benchmark --validate-only
```

Repeat the original live regression (same two cases, expected decisions, and model inputs):

```sh
docker compose exec -w /app/apps/api -e LUMIA_RUN_LIVE_GROQ_TEST=1 api python -m unittest -v test_lab_objective_live
```

Run the provisional pilot explicitly (28 reviewer calls per repetition before provider/structured-output retries):

```sh
docker compose exec -w /app/apps/api api python -m pedagogical_scope_benchmark --allow-provisional --output benchmarks/pedagogical_scope/pilot-run-v4-01.json
```

Use `--repetitions N` to repeat; `--delay SECONDS` adjusts the minimum wait between requests. The runner calls sequentially, not in parallel. Rate limits or other provider errors remain technical failures, not negative decisions. Use a new output filename for each run. Reports include exact dataset SHA-256, protocol, configured model, per-case results, confusion matrix, scope-only false-accept rate, contrast group accuracy and technical error counts. Accuracy includes only resolved candidate decisions, while unresolved candidate counts are explicitly exposed. Case exact matches also check the abstention reason. The returned approved candidate set is scored, **not** the model's internal accuracy on each of the three Boolean judgments. The expected-dimension labels enable analysis by error category.

There are no corpus or student/session writes. Only the explicitly specified report file is created. The benchmark exits nonzero for mismatches or technical errors; an expected baseline failure is useful experimental evidence.
