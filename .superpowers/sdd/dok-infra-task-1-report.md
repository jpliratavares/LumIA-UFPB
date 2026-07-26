# Task 1 Report: Conservative DOK Fallback and Prompt Contract

## Status

Implemented Task 1 on branch `feature/dok-persistence-progression`.

## TDD Evidence

### RED

Added the three required fallback regression tests and a prompt contract test before production changes.

Command:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `4 failed, 4 passed`.

The failures were expected: the old fallback returned DOK 3 for `justifique`, returned confidence `0.8` for fallback DOK 1 and DOK 4, and the old prompt did not contain the cognitive-load contract.

### GREEN

Updated the fallback and prompt, then ran:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `8 passed`.

The fallback now returns DOK 2 with confidence `0.35` for uncertain cases, DOK 1 or DOK 4 with confidence `0.6` only for gated clear cases, and always retains `source="heuristic"`.

## Tests Added or Updated

- Replaced the obsolete keyword-only DOK 3 expectation with the required conservative justification regression test.
- Added direct-recall confidence and extended-investigation confidence tests.
- Added a prompt contract test covering cognitive steps, recall, known procedures, strategic reasoning, planning/synthesis, extended investigation, and rejection of isolated keyword shortcuts.
- Preserved the existing Groq JSON-path test.

## Files Changed

- `apps/api/app/services/dok_service.py`
- `apps/api/app/prompts/dok.py`
- `apps/api/test_dok_service.py`

## Verification

- Focused DOK suite: passed, `8 passed`.
- `git diff --check`: passed with no whitespace errors.
- Full API suite command `python -m pytest apps/api -q`: exceeded the 120-second command timeout without producing a final result. It is not reported as passing.

## Self-Review

- The public `classify_dok(question, subject, client)` interface is unchanged.
- DOK 3 is no longer emitted by the heuristic fallback.
- DOK 4 requires both a long-horizon marker and an extended-work marker.
- The LLM prompt now directs classification by cognitive load rather than isolated words.
- Only the three Task 1 files are intended for the commit; existing unrelated untracked `.superpowers` files were left untouched.

## Reviewer Fixes

### RED

Added regression tests for mixed recall and extended-work evidence, plus isolated `Analise` and `Avalie` prompts.

Command:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `1 failed, 10 passed`.

The failure showed that `Identifique os dados e desenvolva um projeto de pesquisa ao longo do semestre` was incorrectly classified as DOK 1 because direct recall was evaluated first.

### GREEN

Evaluated the DOK 4 extended-work gate before direct recall. The isolated `Analise` and `Avalie` cases remain DOK 2 with confidence `0.35` and source `heuristic`.

Command:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `11 passed`.

The reviewer fix is committed separately from the original Task 1 implementation.

## Second Review Fix

### RED

Added regression tests for `O que e um projeto de pesquisa?` and `Defina um projeto de pesquisa.`.

Command:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `2 failed, 11 passed`.

Both direct-recall questions were incorrectly promoted to DOK 4 because the noun markers `projeto` and `pesquisa` satisfied the extended-work gate.

### GREEN

Added an explicit task/action marker gate (`crie`, `desenvolva`, `investigue`, or `planeje`) to DOK 4. The mixed extended task with `identifique` and `desenvolva` remains DOK 4, while direct recall about an extended-work noun returns DOK 1 with confidence `0.6` and source `heuristic`.

Command:

```text
python -m pytest apps/api/test_dok_service.py -q
```

Result: `13 passed`.
