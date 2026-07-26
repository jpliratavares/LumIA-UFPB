### Task 9: Documentation and Final Verification

**Files:**
- Modify: `docs/architecture/dok_learning_pipeline.md`
- Modify: `docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md` only if implementation choices need clarification.

**Interfaces:**
- Documents final persistence, profile identity, DOK traceability, interaction semantics, cognitive rebuild, pipeline offices, and observability.

- [ ] **Step 1: Update architecture docs**

Update `docs/architecture/dok_learning_pipeline.md` to include:

- `profile_id` as learning identity and `user_id`/RA as external boundary identity;
- final SQLite tables, FKs, CHECKs, indexes, WAL policy;
- DOK provenance columns and methodology/prompt versions;
- academic vs operational interaction semantics;
- profile rebuild from persisted academic evidence only;
- pipeline service boundaries and trace observability;
- legacy migration policy.

- [ ] **Step 2: Run doc check**

```bash
git diff --check docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md
```

Expected: no output.

- [ ] **Step 3: Commit docs**

```bash
git add docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-architectural-consolidation-scientific-traceability-design.md
git commit -m "docs: document consolidated learning architecture"
```

- [ ] **Step 4: Run focused backend verification**

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_interaction_semantics_service.py apps/api/test_question_analysis_service.py apps/api/test_learning_recording_service.py apps/api/test_pipeline_observer.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 5: Run existing Node and frontend checks**

```bash
npm --prefix apps/api test
npm --prefix apps/web run build
```

Expected: PASS. Existing build warnings about Browserslist/chunk size may remain.

- [ ] **Step 6: Run full Python suite**

```bash
python -m pytest apps/api -q
```

Expected: all new and updated tests pass. If existing SIGAA tests remain stale around normalized course names or `profile_id`, report exact failures and decide whether to update them in this branch.

- [ ] **Step 7: Final review**

Generate a final review package from the branch base to HEAD and dispatch a whole-branch reviewer. Fix Critical/Important findings before completion.
