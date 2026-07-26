### Task 6: Final Verification

**Files:**
- Modify only if verification reveals defects.

**Interfaces:**
- Confirms all corrected infrastructure contracts.

- [ ] **Step 1: Run focused backend verification**

Run:

```bash
python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
```

Expected: PASS.

- [ ] **Step 2: Run Node API tests**

Run: `npm --prefix apps/api test`

Expected: PASS.

- [ ] **Step 3: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 4: Run full Python suite**

Run: `python -m pytest apps/api -q`

Expected: new tests pass. The known SIGAA course-name tests may still fail unless separately fixed.

- [ ] **Step 5: Commit final fixes if needed**

If final verification requires code changes:

```bash
git add <fixed-files>
git commit -m "fix: stabilize dok infrastructure correction"
```

