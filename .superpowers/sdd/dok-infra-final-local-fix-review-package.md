# Final Local Fix Review Package

Base: 56f7abb
Head: cb2da11760d3fb615ff48181a0f3a92b7c048478


## Commits

cb2da11 fix: reject compound dok recall fallback

## Diff Stat

 apps/api/app/services/dok_service.py |  6 ++++++
 apps/api/test_dok_service.py         | 10 ++++++++++
 2 files changed, 16 insertions(+)

## Diff
```diff
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
index bc65bea..cdb9de5 100644
--- a/apps/api/app/services/dok_service.py
+++ b/apps/api/app/services/dok_service.py
@@ -20,20 +20,25 @@ def _normalize_text(value: str) -> str:
     normalized = "".join(
         char
         for char in unicodedata.normalize("NFKD", value.lower())
         if not unicodedata.combining(char)
     )
     return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
 
 
 def _heuristic_classify(question: str) -> DOKClassification:
     text = _normalize_text(question)
+    stripped_question = question.strip()
+    has_clause_boundary = any(
+        separator in stripped_question[:-1]
+        for separator in (".", ";", ":", "\n")
+    )
     direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
     non_recall_markers = (
         "explique", "explica", "diferenca", "compare", "comparar", "justifique",
         "justificativa", "evidencia", "evidencias", "conclusao", "converge",
         "metodo", "metodos", "porque", "como", "aplique", "calcule", "resolva",
         "analise", "avalie", "relacione", "demonstre", "demonstracao", "prove",
         "prova", "derive", "derivacao", "procedimento", "passo", "estrategia",
         "planeje", "planejamento", "sintese", "investigue", "investigacao",
     )
     long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
@@ -49,20 +54,21 @@ def _heuristic_classify(question: str) -> DOKClassification:
 
     recall_marker = next(
         (marker for marker in direct_recall_markers if text.startswith(f"{marker} ")),
         None,
     )
     recall_subject = text.removeprefix(recall_marker).strip() if recall_marker else ""
     recall_words = set(recall_subject.split())
     is_clear_recall_only = (
         recall_marker is not None
         and bool(recall_subject)
+        and not has_clause_boundary
         and not recall_words.intersection(non_recall_markers)
         and not recall_words.intersection(("e", "ou", "tambem"))
         and recall_subject not in ("a resposta", "a solucao", "isso", "isto")
     )
     if is_clear_recall_only:
         return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")
 
     return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")
 
 
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
index ed8d072..dc2440c 100644
--- a/apps/api/test_dok_service.py
+++ b/apps/api/test_dok_service.py
@@ -64,20 +64,30 @@ def test_fallback_keeps_listing_with_demonstration_at_dok_2(monkeypatch):
 def test_fallback_keeps_definition_with_proof_at_dok_2(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Defina continuidade e prove o teorema do valor intermediario.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
+def test_fallback_keeps_multi_sentence_recall_and_action_at_dok_2(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Defina continuidade. Apresente o teorema do valor intermediario.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
+
+
 def test_fallback_keeps_identification_with_derivation_at_dok_2(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Identifique a resposta e derive a formula passo a passo.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
```
