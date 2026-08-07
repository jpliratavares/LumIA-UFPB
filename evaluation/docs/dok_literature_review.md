# DOK Literature Review For LumIA Benchmark

## Status

This document is a methodology scaffold, not a completed literature review.
The repository currently contains local PDFs and prior architecture notes, but
the available audit did not extract verified page-level evidence from the DOK
source literature. Therefore this document does not claim human validation or a
complete scholarly review.

## Current Operational Basis

LumIA currently uses `webb_dok_cognitive_load_v1` as the methodology identifier.
The DOK classifier prompt instructs the model to classify by cognitive demand,
not by isolated keywords.

The operational rubric used by the benchmark infrastructure is:

- DOK 1: direct recall, definition, recognition or retrieval.
- DOK 2: known procedure, explanation, comparison or application with limited
  strategic demand.
- DOK 3: strategic reasoning, justification, evidence-based choice or analysis
  requiring non-trivial planning.
- DOK 4: extended investigation, synthesis or project work over time.

## Evidence Limits

The current seed dataset references Webb-style DOK criteria, but it has not been
validated by independent human annotators. The seed exists to validate
infrastructure behavior.

## Required Work Before Scientific Claims

Before presenting this as a scientifically validated benchmark, the project must:

1. Identify canonical DOK sources with bibliographic metadata.
2. Extract page-level criteria for DOK 1-4.
3. Produce examples and counterexamples for each DOK level.
4. Run blind annotation with multiple human annotators.
5. Compute agreement and adjudicate disagreements.
6. Publish limitations and dataset construction decisions.

