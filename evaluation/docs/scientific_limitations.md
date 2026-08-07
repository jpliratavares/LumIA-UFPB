# Scientific Limitations

## Dataset Maturity

The current dataset is a small seed dataset for infrastructure validation. It is
not large enough for stable scientific conclusions.

## Human Validation

No completed independent human annotation process is currently recorded in the
repository. The benchmark infrastructure supports such a process, but the
current seed cases must not be described as a validated gold standard.

## Literature Traceability

Current documentation references DOK methodology but does not yet provide a
complete page-level literature trace. Do not claim page-specific support until
sources are extracted and documented.

## Model Fallback

The LumIA classifier intentionally falls back to heuristic classification for
product resilience. This fallback is not equivalent to the LLM classifier and
can distort scientific evaluation, especially for DOK 3 and DOK 4.

## Reporting

Reports should distinguish:

- infrastructure validation
- synthetic benchmark cases
- literature-derived cases
- human-validated gold standard cases

