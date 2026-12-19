# Categorical assessment lab (experimental branch)

## Run locally
This branch is deliberately **not** merged into main. It introduces a separate developer laboratory, not a change to student or teacher workflows.

With the existing Docker images, use PowerShell in the repository:
```powershell
$env:LUMIA_LAB_ENABLED = "1"
$env:LUMIA_LAB_PASSWORD = Read-Host "Local developer password"
docker compose up -d --no-build
```
Sign in using `developer.lumia` and the configured password. Do not use a real SIGAA password. The branch binds Docker ports to loopback by default; do not set LUMIA_BIND_ADDRESS to a public interface or publish via ngrok. Disable the flag and recreate the API to close access. If the compose stack exists, changed environment/port configuration requires container recreation (not image rebuilding).

## Access
The setup screen has separate **Demonstração (sem IA)** and **Modo ao vivo (IA real)** controls. Live mode discovers subjects containing nonempty, supported material files under the existing shared storage. It excludes internal/hidden files, debug artifacts, empty files and symlinks, and groups known subject aliases. Select any available subject from the dropdown. New uploads through the existing application become discoverable on entering live mode or choosing **Atualizar disciplinas**. No corpus environment variable, additional upload or separate index is required. A Groq API key is required; switching the mode does not call the model until the developer starts a live session.

The lab is opt-in, only in APP_ENV=development, and requires a password supplied by the operator. Reserved login is not sent to SIGAA; a separately signed, audience-scoped JWT expires after 8 hours or API restart. Normal SIGAA JWTs, professor/admin auth and X-User-Id headers cannot authorize any lab endpoint. The developer laboratory token confers no normal professor/student/admin permissions. UI controls render only after a successful capability request. Normal users continue to use their previous UI. No credentials are checked into Git.

The lab writes its sessions exclusively to `DATA_DIR/_dev_lab/sessions.sqlite3`; only the developer can retrieve experimental sessions. No changes to production chat, student profile, guided or analytics data. Only discovered shared corpora are reachable in live mode; no private student folders. Retrieval reuses the existing shared vector store, restricting search to eligible exact source IDs even when the index contains older debug or removed-file chunks. Demo mode uses synthetic material and canned turns, so no API key or inference cost. A real Groq key and a discovered shared corpus enable live mode. There is no automated DOK calibration or student-level scoring: intended DOK is an unvalidated hypothesis, and extracted gaps/achievements are observations pending review. Insufficient evidence remains an explicit status. Source passages are recorded with offered question and evidence quotes are checked against actual student messages.

## Presentation language

The developer-only lab header offers **Português (PT)** and **English (EN)**. Portuguese is the default; the preference is stored locally in the browser. The switch updates the interface immediately and is included in session creation, suggestion selection and student-message requests, so new questions, tutoring replies and model observations use the selected language. Demo fixtures are bilingual. Existing generated content, user messages, course identifiers, source filenames and verbatim documentary/evidence quotations remain unchanged. Start a new session after selecting English for an English-language presentation. For an English objective the existing search planner can propose equivalent Portuguese terminology for retrieval; no translation service, additional inference stage, upload, or container configuration is required. The objective review prompt, dataset and benchmark runner are unchanged; English live behavior still requires provider validation.

## Prototype workflow
- Generate suggested initial questions from retrieved material and optional learning objective; display source and intended DOK candidate.
- With an explicit live learning objective (protocol experimental-v4), a structured search-planning call proposes at most three context-specific equivalent retrieval terms, preserving the original objective. Semantic results are supplemented by lexical matches against accent-normalized, overlapping passages within the existing shared index; this avoids discarding matches located beyond a long chunk's initial characters. The generator must abstain if objective-specific support is absent, and must not turn equivalent retrieval terminology into an additional learning goal. Each candidate needs a literal source quote. A separate model review evaluates three distinct Boolean criteria per candidate: semantic relevance, substantive documentary support, and pedagogical scope relative to the original objective. The review receives the question and source evidence, but not the generator's assigned objective, rationale or DOK. An introductory definition objective does not imply an additional comparison or application task; such tasks are valid when requested. The backend approves a candidate only if all three criteria are true, verifies complete and unique candidate-index coverage, and logs aggregate rejection counts (not source text or prompts). Invalid index coverage is a technical 502, not a corpus rejection. If objective support is absent or no question passes, the API returns a structured 422 and the UI displays a dialog without creating a session. A rejected question does not prove the topic is absent from the entire corpus. Query planning and independent review each consume an extra inference call and are experimental, not validated pedagogical measures; v4 does not add a new inference stage. The search terms are recorded separately from the original objective; no separate index or upload is required.
- The laboratory requests native strict JSON schema output from GPT-OSS 20B/120B (JSON object mode for other configured models), then validates the response with Pydantic. There is at most one additional attempt for incomplete or invalid structured content; a truncated completion receives an increased completion budget. Provider errors, timeouts and invalid output are not treated as evidence that learning material is absent. Logs identify the stage and failure type without recording prompts, source text or model output. Normal non-lab model calls retain their existing request format.
- Select a suggestion or open free chat; selection is not student-authored evidence.
- Student-driven dialogue; model proposes adaptive probing, corrections and possible topic closure.
- Record independent gap/reach observations with exact student quote, raw turns and engagement events separately from intended DOK.
- At predicted topic closure, non-blocking resolution feedback: resolved, partial, unresolved or skipped. Continuing without answering records a dismissal, never a negative result. The prompt is shown at most once per episode. New topic recognition is an experimental model output.
- Resume previous sessions and review recorded indicators. Demo buttons insert synthetic gap/reach inputs; the fixture presents the popup after every second turn (once in a topic).

Theoretical decisions to validate with Erik include knowledge source, calibration, actual DOK rules, threshold/criteria for gap and reach, topic closure quality, assisted vs independent evidence and student consent/retention. No proprietary DOK materials are included. This is a development testbed, not a production research instrument. No automatic question regeneration on document indexing in this prototype: generation is explicit per lab session. Do not expose to real students before validation.

## Regression tests
```powershell
# From apps/api
python -m pytest -q test_dev_lab.py
# From apps/web
npm test
npm run build
```

### Live pedagogical-scope regression (baseline and v4)

`test_lab_objective_live.py` reproduces the observed function/method question with a controlled synthetic passage that explicitly supports both the direct definition and the method–function relationship. Under the introductory objective, only the definition question should pass. Under an objective explicitly asking for the relationship, the original compound question should pass. The human-labelled expectations are held constant for before/after comparison; this evaluates the real reviewer, not retrieval, generation or DOK classification. No student records, corpus uploads or sessions are written. A failure on the baseline is diagnostic rather than an infrastructure error. The opt-in test uses the configured Groq model (two review requests in the usual case; structured-output retries may add calls).

From the repository root, with the API container already running:

```sh
docker compose exec -w /app/apps/api -e LUMIA_RUN_LIVE_GROQ_TEST=1 api python -m unittest -v test_lab_objective_live
```

Observed baseline on commit `788708d390385ba7812ee6e16f5a3a88152dcfcc` (experimental-v3, one operator-reported live run): the introductory case failed because both questions were offered; the explicit relationship case passed. This isolates a scope false positive under controlled documentary support, but is not a prevalence estimate. The v4 change separates the three review criteria and deterministically combines them. The live regression inputs and expected outcomes are preserved in a separate versioned JSON fixture; the data-driven harness checks the same decisions and abstention outcome, using the same execution command. Run it again with the same configured model and repeat across runs before claiming reliability. The original PDF and UI flow remain a separate end-to-end test.

### Data-driven pedagogical-scope evaluation

The original V1.0.0 dataset presented unequal candidate sets within contrast pairs, a methodological confound. Dataset V2.0.0 moves the direct positive controls into separate requests and enforces equality of the full ordered candidate set, subject, and sources within every pair, varying only the top-level learning objective. It contains three regression cases and a provisional synthetic pilot of 38 cases across ten disciplines with the same 42 candidate-level decisions. V1.0.0 remains historical (commit `96a08e37fd9c207d1703fdcb5a2142d08c7644e0`); metrics are not directly comparable across different case counts or candidate compositions. See the [annotation protocol and run instructions](../../apps/api/benchmarks/pedagogical_scope/README.md) and the [research discovery and experimental history](../research/pedagogical-alignment.md). Labels require independent human review before formal evaluation. Neither split changes the reviewer or the existing DOK benchmark.
