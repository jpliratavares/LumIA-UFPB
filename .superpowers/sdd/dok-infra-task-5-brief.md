### Task 5: Documentation Update

**Files:**
- Modify: `docs/architecture/dok_learning_pipeline.md`
- Modify: `docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md` if implementation choices need clarification.

**Interfaces:**
- Documents final contracts.

- [ ] **Step 1: Update architecture docs**

Update `docs/architecture/dok_learning_pipeline.md` to state:

- DOK is LLM-first and classified by cognitive load.
- heuristic fallback is conservative and not a scientific classifier.
- SQLite uses database-enforced FKs with `PRAGMA foreign_keys = ON`.
- `students.profile_id` is the learning-domain parent key.
- `pipeline_metrics.interaction_id` is nullable for pre-interaction failures and FK-linked when present.
- `student_learning_profiles` is derived cache and can be rebuilt from `student_interactions`.

- [ ] **Step 2: Run doc check**

Run: `git diff --check docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md`

Expected: no output.

- [ ] **Step 3: Commit**

Run:

```bash
git add docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md
git commit -m "docs: align dok infrastructure architecture"
```


