# Gold Standard Annotation Protocol

## Purpose

Define a reproducible protocol for turning benchmark questions into a validated
gold standard for DOK classification.

## Current Status

The current dataset is a synthetic seed for infrastructure validation. It must
not be described as a validated human gold standard.

## Roles

- Literature Curator: extracts criteria and limitations from sources.
- Dataset Designer: defines categories, balance and sampling plan.
- Question Generator: creates candidate questions without seeing other
  generators' outputs.
- DOK Annotator: receives only question and context, then records expected DOK,
  rationale, confidence and observations.
- Consensus Builder: resolves disagreements from annotations.
- Dataset Auditor: checks duplicates, balance, coverage, bias and consistency.
- Benchmark Validator: validates schema, versioning and integrity.

## Annotation Input

Annotators receive:

- question
- pedagogical context
- subject/topic when needed for interpretation

Annotators do not receive:

- generator identity
- other annotator decisions
- model predictions

## Annotation Output

Each annotation must include:

- expected DOK
- rationale
- confidence
- observations
- uncertainty flags

## Consensus Rules

For a validated benchmark release, consensus must record:

- number of annotators
- raw labels
- final adjudicated label
- disagreement notes
- reason for excluding ambiguous or insufficient-context cases from accuracy
  calculations when applicable

## Synthetic Cases

Synthetic cases may be used only for infrastructure testing. They must include
an explicit `synthetic: true` marker or equivalent source status and must not be
represented as literature-derived or human validated.

