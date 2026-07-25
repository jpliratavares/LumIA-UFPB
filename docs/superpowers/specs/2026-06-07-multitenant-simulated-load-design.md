# Multi-Tenant Simulated Load Design

## Goal

Create a repeatable automated test that simulates 20 to 30 concurrent tenants using the LumIA API without real SIGAA users, real passwords, Groq, Chroma, or external network dependencies.

## Scope

The test covers simultaneous login, chat creation, concurrent question sending, per-user token accounting, and tenant isolation. It uses deterministic fake users so it can run locally and in CI.

## Architecture

Add a pytest integration test under `apps/api` using FastAPI `TestClient`. The test creates 30 fake users, each with an isolated subject directory in a temporary `DATA_DIR`. SIGAA login is monkeypatched to return one subject per fake user, LLM classification/answering and RAG search/indexing are monkeypatched to fast deterministic functions, and token persistence is isolated from the repository file.

## Data Flow

Each worker logs in through `/sigaa/login`, receives a JWT, creates a chat for its own subject through `/chat`, sends one question through `/chat/{chat_id}/message`, and reads `/api/user/token-info`. After all workers finish, the test attempts cross-tenant access by using one user's token against another user's chat ID and expects `404`.

## Assertions

The test must prove that every simulated user receives its own token and subject, gets an answer for its own question, has exactly one recorded token usage, and cannot access another user's chat. It also verifies that the in-memory chat store contains one isolated chat per tenant.

## Non-Goals

This is not a performance benchmark and does not measure real latency. It does not use real SIGAA credentials or external LLM/vector services.
