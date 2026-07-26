b9ebc71 fix: update chat tests for dok provenance
2c76592 feat: persist dok scientific provenance
 apps/api/app/prompts/dok.py             |  3 ++
 apps/api/app/routes/chat.py             |  5 ++++
 apps/api/app/services/dok_service.py    | 51 ++++++++++++++++++++++-----------
 apps/api/app/services/learning_store.py | 14 +++++----
 apps/api/test_chat_learning_pipeline.py |  8 ++++++
 apps/api/test_dok_service.py            | 46 +++++++++++++++++++++++------
 apps/api/test_learning_store.py         | 29 +++++++++++++++++++
 7 files changed, 127 insertions(+), 29 deletions(-)
diff --git a/apps/api/app/prompts/dok.py b/apps/api/app/prompts/dok.py
index 0b053eb..fe4b141 100644
--- a/apps/api/app/prompts/dok.py
+++ b/apps/api/app/prompts/dok.py
@@ -1,20 +1,23 @@
 """Prompts for Depth of Knowledge classification."""
 
+DOK_PROMPT_VERSION = "dok_prompt_v1"
+
 
 def build_dok_messages(question: str, subject: str | None = None) -> list[dict[str, str]]:
     subject_label = (subject or "disciplina atual").replace("_", " ").strip()
     return [
         {
             "role": "system",
             "content": (
                 "Classifique a pergunta do estudante pela Depth of Knowledge (DOK). "
+                f"Versao do prompt: {DOK_PROMPT_VERSION}. "
                 "Retorne APENAS JSON valido: "
                 '{"level": 1, "confidence": 0.0, "rationale": "texto"}. '
                 "Avalie o numero de etapas cognitivas requeridas, se a resposta exige recordacao direta, "
                 "se o estudante deve aplicar um procedimento conhecido, se exige justificativa, evidencia "
                 "ou raciocinio estrategico, se exige planejamento ou sintese e se implica investigacao estendida. "
                 "Use nivel 1 apenas para recordacao ou definicao direta; nivel 2 para aplicar habilidades ou explicar; "
                 "nivel 3 para raciocinio estrategico, analise ou justificativa; "
                 "nivel 4 apenas para projeto, investigacao ou planejamento estendido. "
                 "Nao use palavras-chave isoladas como atalho: classifique pela carga cognitiva da tarefa. "
                 "confidence deve ser um numero entre 0 e 1."
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 59fd6a8..f514bf2 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -387,20 +387,25 @@ async def send_message(
         if student is None:
             student = _get_or_create_student(user_id, allowed_subjects)
         saved_interaction = save_student_interaction(
             student_id=user_id,
             profile_id=student["profile_id"],
             chat_id=chat_id,
             question=body.message,
             answer=answer,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
+            dok_source=dok.source,
+            dok_methodology_version=dok.methodology_version,
+            dok_prompt_version=dok.prompt_version,
+            dok_classifier_model=dok.classifier_model,
+            dok_rationale=dok.rationale,
             theme=theme,
             subject=subject,
             model=model_used,
             lumia_version=LUMIA_VERSION,
             trace_id=trace_id,
             interaction_type=interaction_semantics.kind,
             interaction_type_confidence=interaction_semantics.confidence,
             interaction_type_reason=interaction_semantics.reason,
             learning_eligible=interaction_semantics.learning_eligible,
         )
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
index 20585b6..06ed301 100644
--- a/apps/api/app/services/dok_service.py
+++ b/apps/api/app/services/dok_service.py
@@ -1,26 +1,32 @@
 """Depth of Knowledge classification with a local deterministic fallback."""
 from dataclasses import dataclass
 import json
 import unicodedata
 
-from app.config import GROQ_API_KEY
-from app.prompts.dok import build_dok_messages
+from app.config import GROQ_API_KEY, GROQ_MODEL
+from app.prompts.dok import DOK_PROMPT_VERSION, build_dok_messages
 from app.services.llm_service import _call_groq, _get_groq_client
 
 
+DOK_METHODOLOGY_VERSION = "webb_dok_cognitive_load_v1"
+
+
 @dataclass(frozen=True)
 class DOKClassification:
     level: int
     confidence: float
     rationale: str
     source: str
+    methodology_version: str
+    prompt_version: str | None
+    classifier_model: str | None
 
 
 def _normalize_text(value: str) -> str:
     normalized = "".join(
         char
         for char in unicodedata.normalize("NFKD", value.lower())
         if not unicodedata.combining(char)
     )
     return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
 
@@ -34,49 +40,54 @@ def _heuristic_classify(question: str) -> DOKClassification:
     )
     direct_recall_markers = ("o que e", "o que sao", "defina", "liste", "identifique")
     non_recall_markers = (
         "explique", "explica", "diferenca", "compare", "comparar", "justifique",
         "justificativa", "evidencia", "evidencias", "conclusao", "converge",
         "metodo", "metodos", "porque", "como", "aplique", "calcule", "resolva",
         "analise", "avalie", "relacione", "demonstre", "demonstracao", "prove",
         "prova", "derive", "derivacao", "procedimento", "passo", "estrategia",
         "planeje", "planejamento", "sintese", "investigue", "investigacao",
     )
-    long_horizon_markers = ("projeto", "investigacao", "ao longo", "planeje", "desenvolva")
-    task_action_markers = ("crie", "desenvolva", "investigue", "planeje")
-    extended_work_markers = ("semestre", "varias etapas", "comparando tres", "pesquisa", "plano")
-
-    if (
-        any(marker in text for marker in long_horizon_markers)
-        and any(marker in text for marker in task_action_markers)
-        and any(marker in text for marker in extended_work_markers)
-    ):
-        return DOKClassification(4, 0.6, "Pergunta de investigacao estendida claramente identificada pelo fallback.", "heuristic")
-
     recall_marker = next(
         (marker for marker in direct_recall_markers if text.startswith(f"{marker} ")),
         None,
     )
     recall_subject = text.removeprefix(recall_marker).strip() if recall_marker else ""
     recall_words = set(recall_subject.split())
     is_clear_recall_only = (
         recall_marker is not None
         and bool(recall_subject)
         and not has_clause_boundary
         and not recall_words.intersection(non_recall_markers)
         and not recall_words.intersection(("e", "ou", "tambem"))
         and recall_subject not in ("a resposta", "a solucao", "isso", "isto")
     )
     if is_clear_recall_only:
-        return DOKClassification(1, 0.6, "Pergunta de recordacao direta claramente identificada pelo fallback.", "heuristic")
+        return DOKClassification(
+            1,
+            0.6,
+            "Pergunta de recordacao direta claramente identificada pelo fallback.",
+            "heuristic",
+            DOK_METHODOLOGY_VERSION,
+            None,
+            None,
+        )
 
-    return DOKClassification(2, 0.35, "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.", "heuristic")
+    return DOKClassification(
+        2,
+        0.35,
+        "Fallback incerto; sem evidencia suficiente para um nivel mais extremo.",
+        "heuristic",
+        DOK_METHODOLOGY_VERSION,
+        None,
+        None,
+    )
 
 
 async def classify_dok(
     question: str,
     subject: str | None = None,
     client=None,
 ) -> DOKClassification:
     if not GROQ_API_KEY:
         return _heuristic_classify(question)
 
@@ -93,13 +104,21 @@ async def classify_dok(
         payload = json.loads(response)
         level = payload["level"]
         confidence = payload["confidence"]
         rationale = payload["rationale"]
         if isinstance(level, bool) or not isinstance(level, int) or level not in (1, 2, 3, 4):
             raise ValueError("Invalid DOK level")
         if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
             raise ValueError("Invalid DOK confidence")
         if not 0.0 <= float(confidence) <= 1.0 or not isinstance(rationale, str):
             raise ValueError("Invalid DOK payload")
-        return DOKClassification(level, float(confidence), rationale, "groq")
+        return DOKClassification(
+            level,
+            float(confidence),
+            rationale,
+            "groq",
+            DOK_METHODOLOGY_VERSION,
+            DOK_PROMPT_VERSION,
+            GROQ_MODEL,
+        )
     except Exception:
         return _heuristic_classify(question)
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index a2e6700..a3b893a 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -685,50 +685,54 @@ def save_student_interaction(
     chat_id: str,
     question: str,
     answer: str,
     dok_level: int,
     dok_confidence: float,
     theme: str | None,
     subject: str | None,
     model: str | None,
     lumia_version: str | None,
     trace_id: str | None,
+    *,
     timestamp: float | None = None,
-    dok_source: str = "legacy",
-    dok_methodology_version: str = "legacy_unknown",
+    dok_source: str | None = None,
+    dok_methodology_version: str | None = None,
     dok_prompt_version: str | None = None,
     dok_classifier_model: str | None = None,
-    dok_rationale: str = "legacy DOK provenance unavailable",
+    dok_rationale: str | None = None,
     interaction_type: str = "academic",
     interaction_type_confidence: float = 1.0,
     interaction_type_reason: str | None = None,
     learning_eligible: bool = True,
 ) -> dict:
     if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
         raise ValueError("dok_level must be between 1 and 4")
     confidence = max(0.0, min(1.0, float(dok_confidence)))
+    resolved_dok_source = dok_source or "legacy"
+    resolved_dok_methodology_version = dok_methodology_version or "legacy_unknown"
+    resolved_dok_rationale = dok_rationale or "legacy DOK provenance unavailable"
     interaction_id = str(uuid.uuid4())
     with _connect() as connection:
         connection.execute(
             """
             INSERT INTO student_interactions
                 (interaction_id, student_id, profile_id, chat_id, question, answer,
                   dok_level, dok_confidence, dok_source, dok_methodology_version,
                   dok_prompt_version, dok_classifier_model, dok_rationale,
                   interaction_type, interaction_type_confidence, interaction_type_reason,
                   learning_eligible, theme, subject, timestamp, model, lumia_version,
                   trace_id)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
             """,
             (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
-             confidence, dok_source, dok_methodology_version, dok_prompt_version,
-             dok_classifier_model, dok_rationale, interaction_type,
+             confidence, resolved_dok_source, resolved_dok_methodology_version,
+             dok_prompt_version, dok_classifier_model, resolved_dok_rationale, interaction_type,
              interaction_type_confidence, interaction_type_reason, learning_eligible, theme,
              subject, timestamp if timestamp is not None else time.time(), model,
              lumia_version, trace_id),
         )
         return _row_to_dict(
             connection.execute(
                 "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
             ).fetchone()
         )
 
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index 10248de..c797b59 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -29,20 +29,23 @@ def _prepare_chat(monkeypatch, tmp_path, create_student=True):
 
     async def fake_classify_prompt(message, subject=None):
         return "quick", message
 
     async def fake_classify_dok(message, subject=None):
         return DOKClassification(
             level=1,
             confidence=0.8,
             rationale="deterministic test classification",
             source="test",
+            methodology_version="webb_dok_cognitive_load_v1",
+            prompt_version="test_chat_pipeline_prompt_v1",
+            classifier_model="deterministic-chat-test-classifier",
         )
 
     monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
     monkeypatch.setattr("app.routes.chat.classify_dok", fake_classify_dok)
     return db_path
 
 
 def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
     db_path = _prepare_chat(monkeypatch, tmp_path)
 
@@ -60,20 +63,25 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
 
     assert response.status_code == 200
     data = response.json()
     assert data["dok_level"] == 1
     assert data["dok_confidence"] > 0
     assert data["trace_id"]
 
     interactions = learning_store.list_student_interactions("alice")
     assert len(interactions) == 1
     assert interactions[0]["question"] == "O que e derivada?"
+    assert interactions[0]["dok_source"] == "test"
+    assert interactions[0]["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
+    assert interactions[0]["dok_prompt_version"] == "test_chat_pipeline_prompt_v1"
+    assert interactions[0]["dok_classifier_model"] == "deterministic-chat-test-classifier"
+    assert interactions[0]["dok_rationale"] == "deterministic test classification"
 
     profile = learning_store.get_student_learning_profile("alice")
     assert profile is not None
     with sqlite3.connect(db_path) as connection:
         row = connection.execute(
             "select trace_id, status, interaction_id, pipeline_times_json, tokens_json, processing_times_json "
             "from pipeline_metrics"
         ).fetchone()
     assert row[0] == data["trace_id"]
     assert row[1] == "success"
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
index 26d7def..e40961a 100644
--- a/apps/api/test_dok_service.py
+++ b/apps/api/test_dok_service.py
@@ -97,23 +97,23 @@ def test_fallback_keeps_identification_with_derivation_at_dok_2(monkeypatch):
 def test_fallback_does_not_promote_justification_keyword_to_dok_3(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Justifique sua resposta sobre limites.")
 
     assert result.level == 2
     assert result.confidence <= 0.5
     assert result.source == "heuristic"
 
 
-def test_dok_level_4_for_design_investigation(monkeypatch):
+def test_fallback_never_returns_dok_4_for_design_investigation(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
-    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4
+    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 2
 
 
 def test_fallback_marks_direct_recall_as_dok_1_with_moderate_confidence(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("O que e uma derivada?")
 
     assert result.level == 1
     assert 0.5 <= result.confidence <= 0.7
     assert result.source == "heuristic"
@@ -132,42 +132,54 @@ def test_fallback_keeps_recall_question_about_extended_work_noun_at_dok_1(monkey
 def test_fallback_keeps_definition_of_extended_work_noun_at_dok_1(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Defina um projeto de pesquisa.")
 
     assert result.level == 1
     assert result.confidence == 0.6
     assert result.source == "heuristic"
 
 
-def test_fallback_marks_explicit_extended_investigation_as_dok_4(monkeypatch):
+def test_fallback_keeps_explicit_extended_investigation_at_dok_2(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify(
         "Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos numericos."
     )
 
-    assert result.level == 4
-    assert 0.5 <= result.confidence <= 0.7
+    assert result.level == 2
+    assert result.confidence == 0.35
     assert result.source == "heuristic"
 
 
-def test_fallback_prefers_extended_investigation_over_direct_recall(monkeypatch):
+def test_fallback_keeps_extended_investigation_with_direct_recall_at_dok_2(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Identifique os dados e desenvolva um projeto de pesquisa ao longo do semestre")
 
-    assert result.level == 4
-    assert result.confidence == 0.6
+    assert result.level == 2
+    assert result.confidence == 0.35
     assert result.source == "heuristic"
 
 
+def test_fallback_never_returns_dok_4(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+
+    result = classify("Desenvolva um projeto de investigacao ao longo do semestre comparando tres metodos.")
+
+    assert result.level == 2
+    assert result.confidence == 0.35
+    assert result.source == "heuristic"
+    assert result.prompt_version is None
+    assert result.classifier_model is None
+
+
 def test_fallback_does_not_promote_analysis_keyword_to_dok_3(monkeypatch):
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
 
     result = classify("Analise os limites.")
 
     assert result.level == 2
     assert result.confidence == 0.35
     assert result.source == "heuristic"
 
 
@@ -203,10 +215,28 @@ def test_dok_uses_groq_json_when_available(monkeypatch):
 
     monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
     monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
     monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)
 
     result = asyncio.run(classify_dok("Analise o grafico"))
 
     assert result.level == 3
     assert result.confidence == 0.91
     assert result.source == "groq"
+
+
+def test_dok_result_contains_methodology_prompt_and_model_for_groq(monkeypatch):
+    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
+        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'
+
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
+    monkeypatch.setattr("app.services.dok_service.GROQ_MODEL", "llama-test")
+    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: object())
+    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)
+
+    result = asyncio.run(classify_dok("Analise o grafico"))
+
+    assert result.source == "groq"
+    assert result.methodology_version == "webb_dok_cognitive_load_v1"
+    assert result.prompt_version == "dok_prompt_v1"
+    assert result.classifier_model == "llama-test"
+    assert result.rationale == "analise"
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
index 80cbbb4..4a096f2 100644
--- a/apps/api/test_learning_store.py
+++ b/apps/api/test_learning_store.py
@@ -147,20 +147,49 @@ def test_student_interaction_round_trips_and_orders_by_timestamp(tmp_path):
     )
 
     interactions = learning_store.list_student_interactions("alice")
 
     assert interactions[0]["interaction_id"] == first["interaction_id"]
     assert interactions[0]["question"] == "O que e derivada?"
     assert interactions[0]["dok_confidence"] == 0.82
     assert interactions[1]["dok_confidence"] == 1.0
 
 
+def test_student_interaction_round_trips_dok_provenance(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])
+
+    row = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Question",
+        answer="Answer",
+        dok_level=2,
+        dok_confidence=0.35,
+        dok_source="heuristic",
+        dok_methodology_version="webb_dok_cognitive_load_v1",
+        dok_prompt_version=None,
+        dok_classifier_model=None,
+        dok_rationale="fallback uncertainty",
+        theme=None,
+        subject="CALCULO_I",
+        model="answer-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+    )
+
+    assert row["dok_source"] == "heuristic"
+    assert row["dok_methodology_version"] == "webb_dok_cognitive_load_v1"
+    assert row["dok_rationale"] == "fallback uncertainty"
+
+
 def test_student_interactions_limit_uses_most_recent_rows_in_chronological_order(tmp_path):
     learning_store.init_learning_store(tmp_path / "learning.sqlite3")
     student = learning_store.upsert_student(
         "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
     )
 
     for index in range(105):
         learning_store.save_student_interaction(
             student_id="alice",
             profile_id=student["profile_id"],
