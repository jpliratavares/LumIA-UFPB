### Task 8: Final Verification and Review Fixes

**Files:**
- Modify only files required to fix final verification or review findings.

**Interfaces:**
- Consumes all previous tasks.

- [ ] **Step 1: Run backend focused suite**

Run:

```bash
python -m pytest apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_student_login_persistence.py apps/api/test_chat_learning_pipeline.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 2: Run known broader backend suite**

Run: `python -m pytest apps/api -q`

Expected: all new tests pass. If the 3 known SIGAA course-name tests still fail with the same underscore-vs-space assertions, record as pre-existing. Any other failure must be fixed.

- [ ] **Step 3: Run Node API tests**

Run: `npm --prefix apps/api test`

Expected: PASS.

- [ ] **Step 4: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 5: Inspect changed files**

Run:

```bash
git status --short
git log --oneline --decorate -8
git diff --stat HEAD~7..HEAD
```

Expected: only intended files plus pre-existing uncommitted `.env.example` and `token_limits.json`.

- [ ] **Step 6: Final commit if fixes were needed**

If fixes were made after Task 7, commit:

```bash
git add <fixed-files>
git commit -m "fix: stabilize dok learning pipeline"
```

