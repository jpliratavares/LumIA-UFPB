# Review Package Task 5

Base: 4c46e4e
Head: 43fe72e0a2f015b2ccfccebf1acd56309a79132b


## Commits

43fe72e docs: align dok infrastructure architecture

## Diff Stat

 .superpowers/sdd/dok-infra-task-5-report.md | 35 +++++++++++++++++++++++++++++
 docs/architecture/dok_learning_pipeline.md  | 33 +++++++++++++++++----------
 2 files changed, 56 insertions(+), 12 deletions(-)

## Diff
```diff
diff --git a/.superpowers/sdd/dok-infra-task-5-report.md b/.superpowers/sdd/dok-infra-task-5-report.md
new file mode 100644
index 0000000..975cc76
--- /dev/null
+++ b/.superpowers/sdd/dok-infra-task-5-report.md
@@ -0,0 +1,35 @@
+# Task 5 Report: Documentation Update
+
+## Changed Files
+
+- `docs/architecture/dok_learning_pipeline.md`
+- `.superpowers/sdd/dok-infra-task-5-report.md`
+
+The design specification did not require clarification and was left unchanged:
+`docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md`.
+
+## Check
+
+Command:
+
+```text
+git diff --check docs/architecture/dok_learning_pipeline.md docs/superpowers/specs/2026-07-25-dok-infrastructure-correction-design.md
+```
+
+Output:
+
+```text
+warning: in the working copy of 'docs/architecture/dok_learning_pipeline.md', LF will be replaced by CRLF the next time Git touches it
+```
+
+No whitespace errors were reported.
+
+## Self-Review
+
+Confirmed the architecture documentation states that DOK is LLM-first and
+classified by cognitive load, the fallback is conservative and not a scientific
+classifier, SQLite foreign keys are enabled, `students.profile_id` is the
+learning-domain parent key, `pipeline_metrics.interaction_id` is nullable for
+pre-interaction failures and FK-linked when present, and
+`student_learning_profiles` is a derived cache rebuildable from
+`student_interactions`.
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
index bc7d196..d441c30 100644
--- a/docs/architecture/dok_learning_pipeline.md
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -8,57 +8,66 @@ and uses JSON text columns for structured values such as subjects and analysis
 results.
 
 It contains four tables:
 
 - `students`: one row per student identity. `id` is the integer primary key;
   `student_id` is unique; and `profile_id` is a unique, stable UUID generated
   on first login. The row also stores the SIGAA user id, display name, role,
   enrolled subjects, and timestamps.
 - `student_interactions`: one row per persisted chat answer. `id` is the
   integer primary key and `interaction_id` is a unique UUID. `student_id` and
-  `profile_id` identify the student by application convention. The row stores
+  `profile_id` identify the student, with `profile_id` linked to the parent
+  `students.profile_id`. The row stores
   the question and answer, DOK level and confidence, theme, subject, model,
   LumIA version, timestamp, chat id, and pipeline `trace_id`.
 - `student_learning_profiles`: the latest cognitive summary for a student.
   `id` is the integer primary key and `student_id` is unique; together with
-  `profile_id`, these identify the current profile for that student. The row
-  stores the cognitive profile JSON, DOK distribution JSON, analysis version,
-  model, LumIA version, and timestamps. Its summary is calculated from the
-  student's `student_interactions` history.
+  `profile_id`, these identify the current profile for that student, with
+  `profile_id` linked to `students.profile_id`. The row stores the cognitive
+  profile JSON, DOK distribution JSON, analysis version, model, LumIA version,
+  and timestamps. It is a derived, rebuildable cache calculated from the
+  student's `student_interactions` history; `student_interactions` is the
+  source of truth for learning evidence.
 - `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
   key and `trace_id` is unique. `student_id`, `chat_id`, and `subject` link the
   execution to its student and chat context by application convention. The
   row stores total and stage timing JSON, token metrics JSON, processing timing
-  JSON, status, model, LumIA version, and creation time.
+  JSON, status, model, LumIA version, creation time, and nullable
+  `interaction_id`. When an interaction was persisted, `interaction_id` is
+  linked by foreign key to `student_interactions.interaction_id`; it remains
+  `NULL` for failures that occur before interaction persistence.
 
-The schema does not declare SQLite `FOREIGN KEY` constraints. The links between
-`students`, `student_interactions`, `student_learning_profiles`, and
-`pipeline_metrics` are therefore application-level conventions maintained by
-the services and their shared identifiers, rather than database-enforced
-relationships.
+SQLite foreign keys are enabled for every connection with `PRAGMA
+foreign_keys = ON`. `students.profile_id` is the stable learning-domain parent
+key. Database-enforced foreign keys link interaction and learning-profile rows
+to that parent key, and link a present pipeline metric `interaction_id` to the
+corresponding student interaction.
 
 ## SIGAA Login
 
 After SIGAA credentials are validated and courses are extracted, the login
 service creates or updates the local student record. First login generates a
 UUID `profile_id`; subsequent upserts for the same `student_id` preserve that
 value while refreshing the SIGAA id, name, role, and subjects. The login also
 creates normalized subject directories, writes `_enrolled.json`, invalidates
 the user's RAG caches, and returns `profile_id` in the login response.
 
 ## Chat Pipeline
 
 For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:
 
 1. Generate a UUID `trace_id` and start timing the request.
 2. Classify the prompt as `quick` or `rag` and classify the question's DOK
-   level, confidence, and theme.
+   level, confidence, and theme. DOK classification is LLM-first and is based
+   on cognitive load. If the LLM is unavailable or returns invalid JSON, a
+   conservative heuristic fallback is used; it is not a scientific classifier
+   and returns low-confidence DOK 2 for ambiguous or moderate cases.
 3. For `quick`, generate an answer without retrieval. For `rag`, ensure the
    subject index exists, retrieve relevant material, and generate an answer
    with that context.
 4. Save non-quick questions to the existing `lumia_questions` ChromaDB
    collection used by analytics.
 5. Ensure the student exists, persist the interaction in SQLite, analyze the
    student's historical interactions, and persist the updated cognitive
    profile and DOK distribution.
 6. Persist pipeline metrics keyed by `trace_id`, including stage timings,
    processing timings, status, and token fields. The response returns the
```
