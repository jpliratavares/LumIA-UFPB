# Review Package Task 4 Re-review 2

Base: ae0068c
Head: 5b7f12c05ec3626d60158ebe944cd8154bada5a8


## Commits

5b7f12c fix: exclude operational interactions from profile rebuild
2c4bf84 fix: apply interaction semantics in chat learning flow
d523330 feat: classify academic and operational interactions

## Diff Stat

 apps/api/app/routes/chat.py                        |  26 +++--
 .../app/services/interaction_semantics_service.py  | 113 +++++++++++++++++++++
 apps/api/app/services/learning_store.py            |  14 ++-
 apps/api/test_chat_learning_pipeline.py            |  99 ++++++++++++++++++
 apps/api/test_interaction_semantics_service.py     |  49 +++++++++
 5 files changed, 290 insertions(+), 11 deletions(-)

## Diff
```diff
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 2574eff..59fd6a8 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -12,20 +12,21 @@ from app.schemas import (
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
 from app.config import LUMIA_VERSION
 from app.services.analytics_service import categorize_question
 from app.services.dok_service import classify_dok
+from app.services.interaction_semantics_service import classify_interaction_semantics
 from app.services.learning_store import (
     get_student,
     rebuild_learning_profile,
     save_pipeline_metrics,
     save_student_interaction,
     upsert_student,
 )
 from app.services.llm_service import _estimate_tokens, answer_with_groq, classify_prompt
 from app.services.questions_service import save_question
 from app.services.materials_service import list_subject_files as get_subject_files
@@ -276,20 +277,28 @@ async def send_message(
     processing_times["dok_classification"] = time.perf_counter() - dok_started_at
     try:
         theme = categorize_question(body.message)
     except Exception as exc:
         logger.warning("Falha ao categorizar pergunta: %s", exc)
         theme = body.message[:80]
 
     prompt_started_at = time.perf_counter()
     prompt_tipo, query_expandida = await classify_prompt(body.message, subject=subject)
     processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
+    semantics_started_at = time.perf_counter()
+    interaction_semantics = classify_interaction_semantics(
+        body.message,
+        subject=subject,
+        recent_messages=chat["messages"],
+        answer_strategy=prompt_tipo,
+    )
+    processing_times["interaction_semantics"] = time.perf_counter() - semantics_started_at
 
     if prompt_tipo == "quick":
         # Resposta rápida sem indexar/buscar
         hits = []
         answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
         processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
@@ -355,21 +364,21 @@ async def send_message(
             answer=answer,
             hits=[],
             log=log_msg,
             model=model_used,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             theme=theme,
             trace_id=trace_id,
         )
 
-    if prompt_tipo != "quick":
+    if prompt_tipo != "quick" and interaction_semantics.learning_eligible:
         try:
             save_question(user_id, subject, body.message, chat_id, answer)
         except Exception as exc:
             logger.warning("Falha ao salvar pergunta: %s", exc)
 
     assistant_msg = {"role": "assistant", "content": answer}
     chat["messages"].append(assistant_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     persistence_status = "success"
@@ -383,27 +392,32 @@ async def send_message(
             chat_id=chat_id,
             question=body.message,
             answer=answer,
             dok_level=dok.level,
             dok_confidence=dok.confidence,
             theme=theme,
             subject=subject,
             model=model_used,
             lumia_version=LUMIA_VERSION,
             trace_id=trace_id,
+            interaction_type=interaction_semantics.kind,
+            interaction_type_confidence=interaction_semantics.confidence,
+            interaction_type_reason=interaction_semantics.reason,
+            learning_eligible=interaction_semantics.learning_eligible,
         )
         interaction_id = saved_interaction["interaction_id"]
-        rebuild_learning_profile(
-            user_id,
-            model=model_used,
-            lumia_version=LUMIA_VERSION,
-        )
+        if interaction_semantics.learning_eligible:
+            rebuild_learning_profile(
+                user_id,
+                model=model_used,
+                lumia_version=LUMIA_VERSION,
+            )
     except Exception as exc:
         persistence_status = "persistence_error"
         logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
     finally:
         _save_metrics(
             trace_id,
             user_id,
             chat_id,
             subject,
             started_at,
diff --git a/apps/api/app/services/interaction_semantics_service.py b/apps/api/app/services/interaction_semantics_service.py
new file mode 100644
index 0000000..b34da22
--- /dev/null
+++ b/apps/api/app/services/interaction_semantics_service.py
@@ -0,0 +1,113 @@
+from dataclasses import dataclass
+import re
+import unicodedata
+
+
+_OPERATIONAL_MARKERS = (
+    "oi",
+    "ola",
+    "bom dia",
+    "boa tarde",
+    "boa noite",
+    "tudo bem",
+    "obrigado",
+    "obrigada",
+    "login",
+    "acesso",
+    "acessar",
+    "upload",
+    "material",
+    "token",
+    "conta",
+    "perfil",
+    "interface",
+    "tela",
+    "horario",
+    "agenda",
+    "nota",
+    "prazo",
+    "matricula",
+)
+
+_ACADEMIC_MARKERS = (
+    "o que e",
+    "definicao",
+    "explique",
+    "explica",
+    "resolver",
+    "resolva",
+    "calcule",
+    "calcular",
+    "compare",
+    "comparar",
+    "analise",
+    "analisar",
+    "exercicio",
+    "questao",
+    "teorema",
+    "derivada",
+)
+
+
+@dataclass(frozen=True)
+class InteractionSemantics:
+    kind: str
+    confidence: float
+    reason: str
+    learning_eligible: bool
+
+
+def _normalize(value: str) -> str:
+    normalized = unicodedata.normalize("NFKD", value)
+    without_accents = "".join(
+        character for character in normalized if not unicodedata.combining(character)
+    )
+    return re.sub(r"\s+", " ", without_accents.lower()).strip()
+
+
+def _contains_marker(message: str, markers: tuple[str, ...]) -> str | None:
+    padded_message = f" {message} "
+    for marker in markers:
+        if " " in marker:
+            if f" {marker} " in padded_message:
+                return marker
+            continue
+        if re.search(rf"(?<![a-z0-9]){re.escape(marker)}(?![a-z0-9])", message):
+            return marker
+    return None
+
+
+def classify_interaction_semantics(
+    message: str,
+    subject: str | None = None,
+    recent_messages: list[dict] | None = None,
+    answer_strategy: str | None = None,
+) -> InteractionSemantics:
+    """Classify learning eligibility independently from answer-routing strategy."""
+    del recent_messages, answer_strategy
+
+    normalized_message = _normalize(message)
+    operational_marker = _contains_marker(normalized_message, _OPERATIONAL_MARKERS)
+    if operational_marker:
+        return InteractionSemantics(
+            kind="operational",
+            confidence=0.8,
+            reason=f"operational marker: {operational_marker}",
+            learning_eligible=False,
+        )
+
+    academic_marker = _contains_marker(normalized_message, _ACADEMIC_MARKERS)
+    if academic_marker:
+        return InteractionSemantics(
+            kind="academic",
+            confidence=0.8,
+            reason=f"academic marker: {academic_marker}",
+            learning_eligible=True,
+        )
+
+    return InteractionSemantics(
+        kind="operational",
+        confidence=0.4,
+        reason="ambiguous message defaults to operational",
+        learning_eligible=False,
+    )
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
index baa0c2e..a2e6700 100644
--- a/apps/api/app/services/learning_store.py
+++ b/apps/api/app/services/learning_store.py
@@ -691,24 +691,24 @@ def save_student_interaction(
     subject: str | None,
     model: str | None,
     lumia_version: str | None,
     trace_id: str | None,
     timestamp: float | None = None,
     dok_source: str = "legacy",
     dok_methodology_version: str = "legacy_unknown",
     dok_prompt_version: str | None = None,
     dok_classifier_model: str | None = None,
     dok_rationale: str = "legacy DOK provenance unavailable",
-    interaction_type: str = "legacy",
-    interaction_type_confidence: float = 0.0,
-    interaction_type_reason: str | None = "legacy interaction semantics unavailable",
-    learning_eligible: int = 0,
+    interaction_type: str = "academic",
+    interaction_type_confidence: float = 1.0,
+    interaction_type_reason: str | None = None,
+    learning_eligible: bool = True,
 ) -> dict:
     if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
         raise ValueError("dok_level must be between 1 and 4")
     confidence = max(0.0, min(1.0, float(dok_confidence)))
     interaction_id = str(uuid.uuid4())
     with _connect() as connection:
         connection.execute(
             """
             INSERT INTO student_interactions
                 (interaction_id, student_id, profile_id, chat_id, question, answer,
@@ -829,21 +829,25 @@ def rebuild_learning_profile(
     from app.services.cognitive_progression_service import (
         analyze_cognitive_progression,
         build_dok_distribution,
     )
 
     profile_id = resolve_profile_id(student_id)
     if profile_id is None:
         return None
 
     student = get_student_by_profile_id(profile_id)
-    interactions = list_student_interactions_by_profile_id(profile_id, limit=None)
+    interactions = [
+        interaction
+        for interaction in list_student_interactions_by_profile_id(profile_id, limit=None)
+        if interaction.get("learning_eligible") == 1
+    ]
     cognitive_profile = analyze_cognitive_progression(interactions)
     dok_distribution = build_dok_distribution(interactions)
     return save_student_learning_profile(
         student_id=student["student_id"],
         profile_id=profile_id,
         cognitive_profile=cognitive_profile,
         dok_distribution=dok_distribution,
         analysis_version=cognitive_profile["analysis_version"],
         model=model,
         lumia_version=lumia_version,
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
index ec1237c..10248de 100644
--- a/apps/api/test_chat_learning_pipeline.py
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -82,20 +82,119 @@ def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch,
     tokens = json.loads(row[4])
     assert tokens["question_tokens"] > 0
     assert tokens["answer_tokens"] > 0
     assert tokens["total_tokens"] > 0
     processing_times = json.loads(row[5])
     assert processing_times["dok_classification"] >= 0
     assert processing_times["prompt_classification"] >= 0
     assert processing_times["answer_generation"] >= 0
 
 
+def test_operational_chat_interaction_does_not_rebuild_learning_profile(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Ola", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    response = TestClient(app).post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "Oi, tudo bem?"},
+    )
+
+    assert response.status_code == 200
+    interactions = learning_store.list_student_interactions("alice")
+    assert len(interactions) == 1
+    assert interactions[0]["interaction_type"] == "operational"
+    assert interactions[0]["learning_eligible"] == 0
+    assert learning_store.get_student_learning_profile("alice") is None
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select status, interaction_id from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == "success"
+    assert row[1] == interactions[0]["interaction_id"]
+
+
+def test_operational_interaction_is_excluded_from_later_academic_profile_rebuild(
+    monkeypatch, tmp_path
+):
+    _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    operational = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "Oi, tudo bem?"},
+    )
+    academic = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert operational.status_code == 200
+    assert academic.status_code == 200
+    interactions = learning_store.list_student_interactions("alice")
+    assert [item["interaction_type"] for item in interactions] == [
+        "operational",
+        "academic",
+    ]
+    profile = learning_store.get_student_learning_profile("alice")
+    assert json.loads(profile["dok_distribution_json"])["total"] == 1
+
+
+def test_operational_rag_message_does_not_feed_question_analytics(monkeypatch, tmp_path):
+    _prepare_chat(monkeypatch, tmp_path)
+    saved_questions = []
+
+    async def fake_classify_prompt(message, subject=None):
+        return "rag", message
+
+    def fake_ensure_store(user_id, subject):
+        return object(), {"chunks": 1}
+
+    def fake_search(user_id, subject, query):
+        return []
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Verifique seus materiais no menu.", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.routes.chat.ensure_store", fake_ensure_store)
+    monkeypatch.setattr("app.routes.chat.search", fake_search)
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr(
+        "app.routes.chat.save_question",
+        lambda *args, **kwargs: saved_questions.append((args, kwargs)),
+    )
+
+    response = TestClient(app).post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "Nao consigo acessar o material de CALCULO_I"},
+    )
+
+    assert response.status_code == 200
+    assert saved_questions == []
+    interactions = learning_store.list_student_interactions("alice")
+    assert interactions[0]["interaction_type"] == "operational"
+    assert interactions[0]["learning_eligible"] == 0
+
+
 def test_live_chat_profile_uses_complete_interaction_history(monkeypatch, tmp_path):
     _prepare_chat(monkeypatch, tmp_path)
     student = learning_store.get_student("alice")
     for index in range(105):
         learning_store.save_student_interaction(
             student_id="alice",
             profile_id=student["profile_id"],
             chat_id="chat-1",
             question=f"Question {index}",
             answer="Answer",
diff --git a/apps/api/test_interaction_semantics_service.py b/apps/api/test_interaction_semantics_service.py
new file mode 100644
index 0000000..19f7828
--- /dev/null
+++ b/apps/api/test_interaction_semantics_service.py
@@ -0,0 +1,49 @@
+from app.services.interaction_semantics_service import classify_interaction_semantics
+
+
+def test_academic_definition_is_learning_eligible():
+    result = classify_interaction_semantics("O que e derivada?", subject="CALCULO_I")
+
+    assert result.kind == "academic"
+    assert result.learning_eligible is True
+    assert result.confidence >= 0.7
+
+
+def test_greeting_is_operational_and_not_learning_eligible():
+    result = classify_interaction_semantics("Oi, tudo bem?", subject="CALCULO_I")
+
+    assert result.kind == "operational"
+    assert result.learning_eligible is False
+
+
+def test_material_access_request_is_operational_even_if_subject_named():
+    result = classify_interaction_semantics(
+        "Nao consigo acessar o material de CALCULO_I", subject="CALCULO_I"
+    )
+
+    assert result.kind == "operational"
+    assert result.learning_eligible is False
+
+
+def test_ambiguous_message_defaults_to_operational():
+    result = classify_interaction_semantics("Pode me ajudar?", subject="CALCULO_I")
+
+    assert result.kind == "operational"
+    assert result.learning_eligible is False
+    assert result.confidence <= 0.5
+
+
+def test_academic_notation_does_not_match_operational_grade_marker():
+    result = classify_interaction_semantics("Explique a notação de limite.", subject="CALCULO_I")
+
+    assert result.kind == "academic"
+    assert result.learning_eligible is True
+
+
+def test_operational_marker_wins_over_academic_marker():
+    result = classify_interaction_semantics(
+        "Explique como acessar o material da disciplina.", subject="CALCULO_I"
+    )
+
+    assert result.kind == "operational"
+    assert result.learning_eligible is False
```
