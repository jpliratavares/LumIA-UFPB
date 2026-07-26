# DOK Fallback Final Review Package

Base: 6dab421
Head: 56f7abb38e0c4f1e45328562cb52c17568e518a4


## Commits

56f7abb fix: tighten conservative dok recall fallback

## Diff Stat

 .superpowers/sdd/dok-infra-final-fix-report.md | 38 ++++++++++++++++++++++++++
 apps/api/app/services/dok_service.py           | 26 ++++++++++++------
 apps/api/test_dok_service.py                   | 30 ++++++++++++++++++++
 3 files changed, 86 insertions(+), 8 deletions(-)

## Diff
```diff
diff --git a/.superpowers/sdd/dok-infra-final-fix-report.md b/.superpowers/sdd/dok-infra-final-fix-report.md
index edbec0d..7da600d 100644
--- a/.superpowers/sdd/dok-infra-final-fix-report.md
+++ b/.superpowers/sdd/dok-infra-final-fix-report.md
@@ -42,10 +42,48 @@ exit 0; only CRLF conversion warnings were emitted
 ## Self-Review
 
 - `init_learning_store()` rebuilds old tables only when the constrained schema
   is absent, and the migration test initializes the migrated database twice.
 - Regression coverage verifies `PRAGMA foreign_key_list`, `PRAGMA
   foreign_keys`, preservation of valid rows, and rejection of orphan writes.
 - DOK regressions cover all three reported mixed-task prompts while existing
   direct-recall and extended-investigation tests remain green.
 - A live chat regression proves the persisted profile includes 106 interactions,
   exceeding the former default 100-row window.
+
+## Second Fix: Conservative Recall-Only Fallback
+
+### Files Changed
+
+- `apps/api/app/services/dok_service.py`
+- `apps/api/test_dok_service.py`
+- `.superpowers/sdd/dok-infra-final-fix-report.md`
+
+### Fix
+
+- Replaced the permissive DOK 1 `startswith()` fallback with a recall-only
+  check that requires a non-empty, single-subject request and rejects compound
+  clauses, generic subjects, and proof, demonstration, derivation,
+  justification, procedure, evidence, comparison, planning, or investigation
+  indicators.
+- Added regressions for listing with demonstration, definition with proof, and
+  identification with a step-by-step derivation. Each now returns heuristic
+  DOK 2 with confidence at or below 0.5.
+
+### Tests
+
+```text
+python -m pytest apps/api/test_dok_service.py -q
+19 passed in 0.13s
+
+python -m pytest apps/api/test_dok_service.py apps/api/test_learning_store.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py apps/api/test_student_login_persistence.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
+64 passed, 5 warnings in 18.56s
+```
+
+### Self-Review
+
+- Clear direct-recall prompts and explicit extended-investigation prompts remain
+  covered by their existing tests.
+- The fallback stays bounded: any uncertain or mixed request reaches the DOK 2,
+  confidence 0.35 heuristic default rather than attempting a higher inference.
+- The focused suite passed; its five warnings are pre-existing deprecations from
+  SWIG types and FastAPI `on_event` usage.
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
index 0f01f02..bc65bea 100644
--- a/apps/api/app/services/dok_service.py
+++ b/apps/api/app/services/dok_service.py
@@ -21,43 +21,53 @@ def _normalize_text(value: str) -> str:
         char
         for char in unicodedata.normalize("NFKD", value.lower())
         if not unicodedata.combining(char)
     )
     return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
 
 
 def _heuristic_classify(question: str) -> DOKClassification:
     text = _normalize_text(question)
     direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
-    complex_task_markers = (
+    non_recall_markers = (
         "explique", "explica", "diferenca", "compare", "comparar", "justifique",
         "justificativa", "evidencia", "evidencias", "conclusao", "converge",
         "metodo", "metodos", "porque", "como", "aplique", "calcule", "resolva",
-        "analise", "avalie", "relacione",
+        "analise", "avalie", "relacione", "demonstre", "demonstracao", "prove",
+        "prova", "derive", "derivacao", "procedimento", "passo", "estrategia",
+        "planeje", "planejamento", "sintese", "investigue", "investigacao",
     )
     long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
     task_action_markers = ("crie", "desenvolva", "investigue", "planeje")
     extended_work_markers = ("semestre", "varias etapas", "comparando tres", "pesquisa", "plano")
 
     if (
         any(marker in text for marker in long_horizon_markers)
         and any(marker in text for marker in task_action_markers)
         and any(marker in text for marker in extended_work_markers)
     ):
         return DOKClassification(4, 0.6, "Pergunta de investigacao estendida claramente identificada pelo fallback.", "heuristic")
 
-    words = set(text.split())
-    is_direct_recall = any(
-        text == marker or text.startswith(f"{marker} ")
-        for marker in direct_recall_markers
-    ) and not words.intersection(complex_task_markers)
-    if is_direct_recall:
+    recall_marker = next(
+        (marker for marker in direct_recall_markers if text.startswith(f"{marker} ")),
+        None,
+    )
+    recall_subject = text.removeprefix(recall_marker).strip() if recall_marker else ""
+    recall_words = set(recall_subject.split())
+    is_clear_recall_only = (
+        recall_marker is not None
+        and bool(recall_subject)
+        and not recall_words.intersection(non_recall_markers)
+        and not recall_words.intersection(("e", "ou", "tambem"))
+        and recall_subject not in ("a resposta", "a solucao", "isso", "isto")
+    )
+    if is_clear_recall_only:
         return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")
 
     return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")
 
 
 async def classify_dok(
     question: str,
     subject: str | None = None,
     client=None,
 ) -> DOKClassification:
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
index 6433679..ed8d072 100644
--- a/apps/api/test_dok_service.py
+++ b/apps/api/test_dok_service.py
@@ -44,20 +44,50 @@ def test_fallback_keeps_comparison_with_identification_at_dok_2(monkeypatch):
 def test_fallback_keeps_identification_with_justification_at_dok_2(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Identifique evidencias e justifique a conclusao.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
+def test_fallback_keeps_listing_with_demonstration_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Liste as solucoes e demonstre que sao unicas.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_definition_with_proof_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Defina continuidade e prove o teorema do valor intermediario.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_identification_with_derivation_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Identifique a resposta e derive a formula passo a passo.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
 def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Justifique sua resposta sobre limites.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
```
