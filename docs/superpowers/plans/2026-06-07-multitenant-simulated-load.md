# Multi-Tenant Simulated Load Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add and run an automated integration test for 30 concurrent simulated tenants using login, chat, questions, token usage, and isolation checks.

**Architecture:** Implement one pytest file that exercises the existing FastAPI app through `TestClient`. Use monkeypatches and temporary directories so the test is deterministic and does not touch real SIGAA, Groq, Chroma, or repository token state.

**Tech Stack:** Python, pytest, FastAPI TestClient, concurrent.futures.

---

### Task 1: Multi-Tenant Integration Test

**Files:**
- Create: `apps/api/test_multitenant_simulated_load.py`

- [ ] **Step 1: Write the failing test**

Create `apps/api/test_multitenant_simulated_load.py` with fixtures that patch `app.main.run_sigaa_login`, `app.main.clean_sigaa_arg`, `app.services.rag_service.DATA_DIR`, `app.services.token_service._cache`, `app.services.llm_service`, and the route-level imported chat helpers. The test should create 30 users, run login/chat/message/token-info flows concurrently, then assert isolation and cross-tenant `404`.

- [ ] **Step 2: Run test to verify behavior**

Run: `python -m pytest apps/api/test_multitenant_simulated_load.py -q`

Expected before fixes: fail if the new test exposes a tenant isolation or concurrency problem.

- [ ] **Step 3: Implement only needed fixes**

If the test fails because existing code has a real isolation or concurrency issue, make the minimal production change in the affected service. If the test passes, keep the production code unchanged because the requested system test has been added.

- [ ] **Step 4: Run focused verification**

Run: `python -m pytest apps/api/test_multitenant_simulated_load.py -q`

Expected: pass with one multi-tenant integration test.

- [ ] **Step 5: Run nearby regression tests**

Run: `python -m pytest apps/api/test_chat_persistence.py apps/api/test_sigaa_sync_service.py apps/api/test_llm_subject_context.py -q`

Expected: pass.
