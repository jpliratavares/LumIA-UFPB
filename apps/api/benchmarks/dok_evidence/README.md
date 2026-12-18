# Evidence-first DOK — experimental increment

Additive prototype inspired by the discussion with Hugo. No existing DOK,
student analytics, Dev Lab routes, production data or UI changes.

- The LLM gets the target, explicit criteria, and identified source passages,
  not the categorical rules or an existing DOK prediction.
- Three categorical states: supported, contradicted, insufficient.
- The validator verifies literal quotations, exact source identity, complete
  criterion coverage and at least one citation from the evaluated target.
  Assistant/model text and course material cannot independently demonstrate
  student reasoning. Literal existence is not semantic entailment.
- Invalid citations downgrade to insufficient with machine-readable audit
  status. Missing/duplicate criteria are protocol errors (not educational
  abstention). Model and provider failures are not swallowed.
- The deterministic rule engine only accepts explicitly configured profiles.
  It abstains when no profile matches, competing levels remain possible, or
  matching rules conflict. No sum of positive criteria, no lexical scoring.
- Task demand and student demonstrations are separate targets; neither
  establishes student proficiency. A student-target category is not a
  psychometrically validated DOK measure.

The sample contains **no final DOK rules**, deliberately: the research team
must define, version and validate those mappings. Unit tests use synthetic
rules to exercise the software, not to endorse a pedagogy.

## Run from apps/api

Offline (uses a hand-authored extraction, no model inference):

```sh
python -m unittest -v test_dok_evidence_experiment
python -m app.services.dok_evidence_experiment benchmarks/dok_evidence/illustrative_case.json --extraction benchmarks/dok_evidence/illustrative_extraction.json
```

Live (requires the existing Groq configuration, uses the Dev Lab strict
structured-output path and may incur inference usage):

```sh
python -m app.services.dok_evidence_experiment benchmarks/dok_evidence/illustrative_case.json --live
```

For real student information, use appropriately authorized/deidentified data;
the example is synthetic and the CLI prints evidence verbatim.

## Next increment

1. Define criterion wording and decision rules with the pedagogical team.
2. Annotate a held-out set separately for criteria and task DOK; report
   independent annotator agreement and adjudication.
3. Compare direct DOK vs evidence-first with the same model and identical
   question, context and retrieval input. Record raw/effective criterion
   states, citation validity, final label, abstention coverage, accuracy on
   answered items, overall correct proportion, confusion matrix, latency
   and token usage. Repeat runs to assess extraction variability.
4. Only then add a Dev Lab toggle, leaving the current classifier as baseline.
