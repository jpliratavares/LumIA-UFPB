# Review Package Task 4

Base: ae0068c
Head: d52333007ea943116f2b8635d36d246a0130b405


## Commits

d523330 feat: classify academic and operational interactions

## Diff Stat

 .../app/services/interaction_semantics_service.py  | 105 +++++++++++++++++++++
 apps/api/app/services/learning_store.py            |   8 +-
 apps/api/test_interaction_semantics_service.py     |  33 +++++++
 3 files changed, 142 insertions(+), 4 deletions(-)

## Diff
```diff
diff --git a/apps/api/app/services/interaction_semantics_service.py b/apps/api/app/services/interaction_semantics_service.py
new file mode 100644
index 0000000..fff8bbc
--- /dev/null
+++ b/apps/api/app/services/interaction_semantics_service.py
@@ -0,0 +1,105 @@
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
+    return next((marker for marker in markers if marker in message), None)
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
index baa0c2e..a746810 100644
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
diff --git a/apps/api/test_interaction_semantics_service.py b/apps/api/test_interaction_semantics_service.py
new file mode 100644
index 0000000..18152ea
--- /dev/null
+++ b/apps/api/test_interaction_semantics_service.py
@@ -0,0 +1,33 @@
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
```
