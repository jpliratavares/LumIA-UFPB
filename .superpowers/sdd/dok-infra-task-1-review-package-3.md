# Review Package DOK Infra Task 1 Re-review 3

## Base
0dbb5f6

## Head
f9cd76f9264f10fcdffc8ff45cfe970363fba9c0

## Commits
f9cd76f fix: guard dok fallback action intent
c7b78ed fix: prioritize extended dok fallback
14a22aa fix: make dok fallback conservative

## Stat
 apps/api/app/prompts/dok.py          |  8 ++-
 apps/api/app/services/dok_service.py | 26 ++++++----
 apps/api/test_dok_service.py         | 94 +++++++++++++++++++++++++++++++++++-
 3 files changed, 114 insertions(+), 14 deletions(-)

## Diff
diff --git a/apps/api/app/prompts/dok.py b/apps/api/app/prompts/dok.py
index 23d9dfe..0b053eb 100644
--- a/apps/api/app/prompts/dok.py
+++ b/apps/api/app/prompts/dok.py
@@ -3,21 +3,25 @@
 
 def build_dok_messages(question: str, subject: str | None = None) -> list[dict[str, str]]:
     subject_label = (subject or "disciplina atual").replace("_", " ").strip()
     return [
         {
             "role": "system",
             "content": (
                 "Classifique a pergunta do estudante pela Depth of Knowledge (DOK). "
                 "Retorne APENAS JSON valido: "
                 '{"level": 1, "confidence": 0.0, "rationale": "texto"}. '
-                "Use nivel 1 para recordar ou definir; nivel 2 para aplicar habilidades ou explicar; "
+                "Avalie o numero de etapas cognitivas requeridas, se a resposta exige recordacao direta, "
+                "se o estudante deve aplicar um procedimento conhecido, se exige justificativa, evidencia "
+                "ou raciocinio estrategico, se exige planejamento ou sintese e se implica investigacao estendida. "
+                "Use nivel 1 apenas para recordacao ou definicao direta; nivel 2 para aplicar habilidades ou explicar; "
                 "nivel 3 para raciocinio estrategico, analise ou justificativa; "
-                "nivel 4 para investigacao, sintese ou criacao estendida. "
+                "nivel 4 apenas para projeto, investigacao ou planejamento estendido. "
+                "Nao use palavras-chave isoladas como atalho: classifique pela carga cognitiva da tarefa. "
                 "confidence deve ser um numero entre 0 e 1."
             ),
         },
         {
             "role": "user",
             "content": f"Disciplina: {subject_label}\nPergunta: {question}",
         },
     ]
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
index 8841edf..593d329 100644
--- a/apps/api/app/services/dok_service.py
+++ b/apps/api/app/services/dok_service.py
@@ -20,30 +20,36 @@ def _normalize_text(value: str) -> str:
     normalized = "".join(
         char
         for char in unicodedata.normalize("NFKD", value.lower())
         if not unicodedata.combining(char)
     )
     return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
 
 
 def _heuristic_classify(question: str) -> DOKClassification:
     text = _normalize_text(question)
-    rules = (
-        (4, ("investigacao", "investigue", "crie", "projeto", "desenvolva", "planeje"), "A pergunta solicita criacao ou investigacao estendida."),
-        (3, ("justifique", "analise", "avalie", "argumente", "demonstre"), "A pergunta exige analise, justificativa ou raciocinio estrategico."),
-        (2, ("explique", "compare", "diferenca", "aplique", "calcule", "resolva"), "A pergunta solicita explicacao, comparacao ou aplicacao de habilidade."),
-        (1, ("o que e", "o que sao", "defina", "qual e", "liste", "identifique"), "A pergunta solicita recordacao ou definicao."),
-    )
-    for level, markers, rationale in rules:
-        if any(marker in text for marker in markers):
-            return DOKClassification(level, 0.8, rationale, "heuristic")
-    return DOKClassification(2, 0.45, "Sem marcador explicito; classificado no nivel intermediario.", "heuristic")
+    direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
+    long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
+    task_action_markers = ("crie", "desenvolva", "investigue", "planeje")
+    extended_work_markers = ("semestre", "varias etapas", "comparando tres", "pesquisa", "plano")
+
+    if (
+        any(marker in text for marker in long_horizon_markers)
+        and any(marker in text for marker in task_action_markers)
+        and any(marker in text for marker in extended_work_markers)
+    ):
+        return DOKClassification(4, 0.6, "Pergunta de investigacao estendida claramente identificada pelo fallback.", "heuristic")
+
+    if any(marker in text for marker in direct_recall_markers):
+        return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")
+
+    return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")
 
 
 async def classify_dok(
     question: str,
     subject: str | None = None,
     client=None,
 ) -> DOKClassification:
     if not GROQ_API_KEY:
         return _heuristic_classify(question)
 
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
index 0df406a..c3f6668 100644
--- a/apps/api/test_dok_service.py
+++ b/apps/api/test_dok_service.py
@@ -1,42 +1,132 @@
 import asyncio
 
+from app.prompts.dok import build_dok_messages
 from app.services.dok_service import classify_dok
 
 
 def classify(text):
     return asyncio.run(classify_dok(text, subject="CALCULO_I"))
 
 
 def test_dok_level_1_for_recall_definition(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
     result = classify("O que e uma derivada?")
     assert result.level == 1
     assert 0.0 <= result.confidence <= 1.0
     assert result.source == "heuristic"
 
 
 def test_dok_level_2_for_explain_compare(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
     assert classify("Explique a diferenca entre limite e derivada").level == 2
 
 
-def test_dok_level_3_for_justify_analyze(monkeypatch):
+def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
-    assert classify("Justifique por que esta funcao nao e continua").level == 3
+
+    result = classify("Justifique sua resposta sobre limites.")
+
+    assert result.level == 2
+    assert result.confidence <= 0.5
+    assert result.source == "heuristic"
 
 
 def test_dok_level_4_for_design_investigation(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
     assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4
 
 
+def test_fallback_marks_direct_recall_as_dok_1_with_moderate_confidence(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("O que e uma derivada?")
+
+    assert result.level == 1
+    assert 0.5 <= result.confidence <= 0.7
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_recall_question_about_extended_work_noun_at_dok_1(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("O que e um projeto de pesquisa?")
+
+    assert result.level == 1
+    assert result.confidence == 0.6
+    assert result.source == "heuristic"
+
+
+def test_fallback_keeps_definition_of_extended_work_noun_at_dok_1(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Defina um projeto de pesquisa.")
+
+    assert result.level == 1
+    assert result.confidence == 0.6
+    assert result.source == "heuristic"
+
+
+def test_fallback_marks_explicit_extended_investigation_as_dok_4(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify(
+        "Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos numericos."
+    )
+
+    assert result.level == 4
+    assert 0.5 <= result.confidence <= 0.7
+    assert result.source == "heuristic"
+
+
+def test_fallback_prefers_extended_investigation_over_direct_recall(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Identifique os dados e desenvolva um projeto de pesquisa ao longo do semestre")
+
+    assert result.level == 4
+    assert result.confidence == 0.6
+    assert result.source == "heuristic"
+
+
+def test_fallback_does_not_promote_analysis_keyword_to_dok_3(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Analise os limites.")
+
+    assert result.level == 2
+    assert result.confidence == 0.35
+    assert result.source == "heuristic"
+
+
+def test_fallback_does_not_promote_evaluation_keyword_to_dok_3(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Avalie os limites.")
+
+    assert result.level == 2
+    assert result.confidence == 0.35
+    assert result.source == "heuristic"
+
+
+def test_dok_prompt_classifies_cognitive_load_instead_of_keywords():
+    system_prompt = build_dok_messages("Analise a situacao.")[0]["content"].lower()
+
+    assert "numero de etapas cognitivas" in system_prompt
+    assert "recordacao direta" in system_prompt
+    assert "procedimento conhecido" in system_prompt
+    assert "justificativa, evidencia ou raciocinio estrategico" in system_prompt
+    assert "planejamento ou sintese" in system_prompt
+    assert "investigacao estendida" in system_prompt
+    assert "nao use palavras-chave isoladas" in system_prompt
+
+
 class FakeClient:
     pass
 
 
 def test_dok_uses_groq_json_when_available(monkeypatch):
     async def fake_call(client, messages, temperature=0.1, max_tokens=120):
         return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'
 
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
     monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
