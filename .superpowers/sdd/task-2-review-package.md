# Review Package Task 2

## Base
27d4bac

## Head
e910af2040a4247a021619e994eb407c51cbca4e

## Commits
e910af2 feat: add dok classifier and prompt modules

## Stat
 apps/api/app/prompts/__init__.py              |  1 +
 apps/api/app/prompts/analytics.py             | 22 +++++++
 apps/api/app/prompts/cognitive_progression.py | 14 ++++
 apps/api/app/prompts/dok.py                   | 23 +++++++
 apps/api/app/prompts/educational_answer.py    | 59 +++++++++++++++++
 apps/api/app/services/dok_service.py          | 72 +++++++++++++++++++++
 apps/api/app/services/llm_service.py          | 93 +++++++--------------------
 apps/api/test_dok_service.py                  | 49 ++++++++++++++
 8 files changed, 263 insertions(+), 70 deletions(-)

## Diff
diff --git a/apps/api/app/prompts/__init__.py b/apps/api/app/prompts/__init__.py
new file mode 100644
index 0000000..e5bb4ea
--- /dev/null
+++ b/apps/api/app/prompts/__init__.py
@@ -0,0 +1 @@
+"""Prompt builders used by LumIA services."""
diff --git a/apps/api/app/prompts/analytics.py b/apps/api/app/prompts/analytics.py
new file mode 100644
index 0000000..0c54210
--- /dev/null
+++ b/apps/api/app/prompts/analytics.py
@@ -0,0 +1,22 @@
+"""Prompts for analytics topic extraction."""
+
+
+ANALYTICS_TOPIC_SYSTEM_PROMPT = (
+    "Você extrai o TÓPICO/ASSUNTO da dúvida de forma AMPLA e GERAL, não a pergunta exata. "
+    "Para cada pergunta, retorne o tema da dúvida em 2-6 palavras, como um professor categorizaria. "
+    "Exemplos: 'como calculo limites?' -> 'Cálculo de Limites'; 'E, integrais?' -> 'Cálculo de Integrais'; "
+    "'o que é aritmética?' -> 'O que é Aritmética'; 'me dá exemplos de derivadas' -> 'Exemplos de Derivadas'. "
+    "Use forma substantiva (Cálculo de X, O que são Y, Exemplos de Z). "
+    "Responda com os tópicos na MESMA ORDEM das perguntas, um por linha, sem numeração."
+)
+
+
+def build_analytics_topic_messages(questions: list[str]) -> list[dict[str, str]]:
+    numbered = "\n".join(f"{index + 1}. {question[:200]}" for index, question in enumerate(questions))
+    return [
+        {"role": "system", "content": ANALYTICS_TOPIC_SYSTEM_PROMPT},
+        {
+            "role": "user",
+            "content": f"Perguntas dos estudantes:\n{numbered}\n\nListe os tópicos amplos, um por linha:",
+        },
+    ]
diff --git a/apps/api/app/prompts/cognitive_progression.py b/apps/api/app/prompts/cognitive_progression.py
new file mode 100644
index 0000000..99c4586
--- /dev/null
+++ b/apps/api/app/prompts/cognitive_progression.py
@@ -0,0 +1,14 @@
+"""Prompts reserved for cognitive progression explanations."""
+
+
+COGNITIVE_PROGRESSION_SYSTEM_PROMPT = (
+    "Você explica a progressão cognitiva de estudantes usando níveis DOK. "
+    "Descreva tendências com cautela e não faça inferências além dos dados fornecidos."
+)
+
+
+def build_cognitive_progression_messages(summary: str) -> list[dict[str, str]]:
+    return [
+        {"role": "system", "content": COGNITIVE_PROGRESSION_SYSTEM_PROMPT},
+        {"role": "user", "content": summary},
+    ]
diff --git a/apps/api/app/prompts/dok.py b/apps/api/app/prompts/dok.py
new file mode 100644
index 0000000..23d9dfe
--- /dev/null
+++ b/apps/api/app/prompts/dok.py
@@ -0,0 +1,23 @@
+"""Prompts for Depth of Knowledge classification."""
+
+
+def build_dok_messages(question: str, subject: str | None = None) -> list[dict[str, str]]:
+    subject_label = (subject or "disciplina atual").replace("_", " ").strip()
+    return [
+        {
+            "role": "system",
+            "content": (
+                "Classifique a pergunta do estudante pela Depth of Knowledge (DOK). "
+                "Retorne APENAS JSON valido: "
+                '{"level": 1, "confidence": 0.0, "rationale": "texto"}. '
+                "Use nivel 1 para recordar ou definir; nivel 2 para aplicar habilidades ou explicar; "
+                "nivel 3 para raciocinio estrategico, analise ou justificativa; "
+                "nivel 4 para investigacao, sintese ou criacao estendida. "
+                "confidence deve ser um numero entre 0 e 1."
+            ),
+        },
+        {
+            "role": "user",
+            "content": f"Disciplina: {subject_label}\nPergunta: {question}",
+        },
+    ]
diff --git a/apps/api/app/prompts/educational_answer.py b/apps/api/app/prompts/educational_answer.py
new file mode 100644
index 0000000..3965c18
--- /dev/null
+++ b/apps/api/app/prompts/educational_answer.py
@@ -0,0 +1,59 @@
+"""Prompts for material-grounded educational answers."""
+
+
+def build_educational_answer_messages(
+    question: str,
+    history_block: str,
+    subject_label: str,
+    *,
+    quick_mode: bool = False,
+    context_block: str = "",
+    chunk_hint: str = "",
+) -> list[dict[str, str]]:
+    if quick_mode:
+        user_content = f"""
+Disciplina selecionada: {subject_label}
+Mensagem do usuario: {question}
+
+Historico recente:
+{history_block}
+
+Responda em portugues brasileiro. Seja cordial e breve.
+"""
+        system_content = (
+            "Você é o LumIA, assistente acadêmico da UFPB. "
+            "O usuário enviou uma saudação ou mensagem que não requer busca nos materiais. "
+            "Responda de forma cordial e convide-o a fazer uma pergunta sobre o conteúdo da disciplina. "
+            "Mantenha-se no escopo: você ajuda com dúvidas sobre os materiais das disciplinas."
+        )
+    else:
+        user_content = f"""
+Disciplina selecionada: {subject_label}
+Pergunta do usuario: {question}
+{chunk_hint}
+Contexto recuperado:
+{context_block if context_block else 'Nenhum contexto encontrado.'}
+
+Historico recente:
+{history_block}
+
+Responda em portugues brasileiro. Seja direto e cordial.
+"""
+        system_content = (
+            "Você é o LumIA, assistente acadêmico da UFPB. "
+            "Responda APENAS usando o contexto fornecido dos materiais da disciplina. "
+            "Nunca invente informações ou responda sobre assuntos fora dos materiais. "
+            "Se não houver contexto suficiente, diga que a pergunta está fora do escopo "
+            "e peça uma pergunta relacionada aos materiais da disciplina."
+        )
+
+    subject_instruction = (
+        f"A conversa atual esta dentro da disciplina: {subject_label}. "
+        "Use esse dado como contexto obrigatorio. "
+        "Se o usuario disser apenas um tema, interprete-o dentro dessa disciplina; "
+        "nao pergunte qual e a area ou disciplina. "
+    )
+    return [
+        {"role": "system", "content": subject_instruction + system_content},
+        {"role": "user", "content": user_content},
+    ]
diff --git a/apps/api/app/services/dok_service.py b/apps/api/app/services/dok_service.py
new file mode 100644
index 0000000..8841edf
--- /dev/null
+++ b/apps/api/app/services/dok_service.py
@@ -0,0 +1,72 @@
+"""Depth of Knowledge classification with a local deterministic fallback."""
+from dataclasses import dataclass
+import json
+import unicodedata
+
+from app.config import GROQ_API_KEY
+from app.prompts.dok import build_dok_messages
+from app.services.llm_service import _call_groq, _get_groq_client
+
+
+@dataclass(frozen=True)
+class DOKClassification:
+    level: int
+    confidence: float
+    rationale: str
+    source: str
+
+
+def _normalize_text(value: str) -> str:
+    normalized = "".join(
+        char
+        for char in unicodedata.normalize("NFKD", value.lower())
+        if not unicodedata.combining(char)
+    )
+    return " ".join("".join(char if char.isalnum() else " " for char in normalized).split())
+
+
+def _heuristic_classify(question: str) -> DOKClassification:
+    text = _normalize_text(question)
+    rules = (
+        (4, ("investigacao", "investigue", "crie", "projeto", "desenvolva", "planeje"), "A pergunta solicita criacao ou investigacao estendida."),
+        (3, ("justifique", "analise", "avalie", "argumente", "demonstre"), "A pergunta exige analise, justificativa ou raciocinio estrategico."),
+        (2, ("explique", "compare", "diferenca", "aplique", "calcule", "resolva"), "A pergunta solicita explicacao, comparacao ou aplicacao de habilidade."),
+        (1, ("o que e", "o que sao", "defina", "qual e", "liste", "identifique"), "A pergunta solicita recordacao ou definicao."),
+    )
+    for level, markers, rationale in rules:
+        if any(marker in text for marker in markers):
+            return DOKClassification(level, 0.8, rationale, "heuristic")
+    return DOKClassification(2, 0.45, "Sem marcador explicito; classificado no nivel intermediario.", "heuristic")
+
+
+async def classify_dok(
+    question: str,
+    subject: str | None = None,
+    client=None,
+) -> DOKClassification:
+    if not GROQ_API_KEY:
+        return _heuristic_classify(question)
+
+    try:
+        resolved_client = client or _get_groq_client()
+        if resolved_client is None:
+            raise RuntimeError("Groq client is unavailable")
+        response = await _call_groq(
+            resolved_client,
+            build_dok_messages(question, subject),
+            temperature=0.1,
+            max_tokens=120,
+        )
+        payload = json.loads(response)
+        level = payload["level"]
+        confidence = payload["confidence"]
+        rationale = payload["rationale"]
+        if isinstance(level, bool) or not isinstance(level, int) or level not in (1, 2, 3, 4):
+            raise ValueError("Invalid DOK level")
+        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
+            raise ValueError("Invalid DOK confidence")
+        if not 0.0 <= float(confidence) <= 1.0 or not isinstance(rationale, str):
+            raise ValueError("Invalid DOK payload")
+        return DOKClassification(level, float(confidence), rationale, "groq")
+    except Exception:
+        return _heuristic_classify(question)
diff --git a/apps/api/app/services/llm_service.py b/apps/api/app/services/llm_service.py
index 3373d19..b092e6f 100644
--- a/apps/api/app/services/llm_service.py
+++ b/apps/api/app/services/llm_service.py
@@ -6,20 +6,22 @@ import os
 import unicodedata
 from typing import Dict, List, Literal, Tuple
 
 from app.config import (
     GROQ_API_KEY,
     GROQ_MODEL,
     GROQ_MAX_CONTEXT_CHARS,
     GROQ_MAX_CHARS_PER_HIT,
     GROQ_MAX_TOKENS,
 )
+from app.prompts.analytics import build_analytics_topic_messages
+from app.prompts.educational_answer import build_educational_answer_messages
 
 # Aproximação: ~4 caracteres por token (pt-BR)
 CHARS_PER_TOKEN = 4
 HISTORY_MAX_MESSAGES = 20
 HISTORY_MAX_CHARS = 6000
 HISTORY_MAX_CHARS_PER_MESSAGE = 1200
 GROQ_RETRY_MAX_ATTEMPTS = int(os.getenv("GROQ_RETRY_MAX_ATTEMPTS", "4"))
 GROQ_RETRY_BASE_SECONDS = float(os.getenv("GROQ_RETRY_BASE_SECONDS", "1.0"))
 GROQ_RETRY_MAX_SLEEP_SECONDS = float(os.getenv("GROQ_RETRY_MAX_SLEEP_SECONDS", "30.0"))
 
@@ -241,77 +243,42 @@ def build_groq_prompt(
     hits: List[Dict[str, str]],
     history: List[Dict[str, str]],
     quick_mode: bool = False,
     chunk_info: Tuple[int, int] | None = None,
     subject: str | None = None,
 ) -> list:
     """Monta mensagens para o Groq, truncando contexto para respeitar limite de tokens."""
     history_block = _build_history_block(history)
     subject_label = _format_subject_for_prompt(subject)
     if quick_mode:
-        user_content = f"""
-Disciplina selecionada: {subject_label}
-Mensagem do usuario: {question}
-
-Historico recente:
-{history_block}
-
-Responda em portugues brasileiro. Seja cordial e breve.
-"""
-        system_content = (
-            "Você é o LumIA, assistente acadêmico da UFPB. "
-            "O usuário enviou uma saudação ou mensagem que não requer busca nos materiais. "
-            "Responda de forma cordial e convide-o a fazer uma pergunta sobre o conteúdo da disciplina. "
-            "Mantenha-se no escopo: você ajuda com dúvidas sobre os materiais das disciplinas."
+        return build_educational_answer_messages(
+            question, history_block, subject_label, quick_mode=True
         )
-    else:
-        parts = []
-        budget = GROQ_MAX_CONTEXT_CHARS - len(question) - len(history_block) - 500
-        per_hit = min(GROQ_MAX_CHARS_PER_HIT, max(200, budget // max(len(hits), 1)))
-        for h in hits:
-            txt = _truncate_for_groq(h.get("text", ""), per_hit)
-            parts.append(f"Fonte: {h.get('source', '?')}\nTrecho: {txt}")
-        context_block = "\n\n".join(parts)
-        chunk_hint = ""
-        if chunk_info:
-            idx, total = chunk_info
-            chunk_hint = f"\n[Trecho {idx} de {total} do material. Responda com base apenas neste trecho. Seja objetivo.]\n"
-        user_content = f"""
-Disciplina selecionada: {subject_label}
-Pergunta do usuario: {question}
-{chunk_hint}
-Contexto recuperado:
-{context_block if context_block else 'Nenhum contexto encontrado.'}
-
-Historico recente:
-{history_block}
-
-Responda em portugues brasileiro. Seja direto e cordial.
-"""
-        system_content = (
-            "Você é o LumIA, assistente acadêmico da UFPB. "
-            "Responda APENAS usando o contexto fornecido dos materiais da disciplina. "
-            "Nunca invente informações ou responda sobre assuntos fora dos materiais. "
-            "Se não houver contexto suficiente, diga que a pergunta está fora do escopo "
-            "e peça uma pergunta relacionada aos materiais da disciplina."
-        )
-    subject_instruction = (
-        f"A conversa atual esta dentro da disciplina: {subject_label}. "
-        "Use esse dado como contexto obrigatorio. "
-        "Se o usuario disser apenas um tema, interprete-o dentro dessa disciplina; "
-        "nao pergunte qual e a area ou disciplina. "
+
+    parts = []
+    budget = GROQ_MAX_CONTEXT_CHARS - len(question) - len(history_block) - 500
+    per_hit = min(GROQ_MAX_CHARS_PER_HIT, max(200, budget // max(len(hits), 1)))
+    for h in hits:
+        txt = _truncate_for_groq(h.get("text", ""), per_hit)
+        parts.append(f"Fonte: {h.get('source', '?')}\nTrecho: {txt}")
+    context_block = "\n\n".join(parts)
+    chunk_hint = ""
+    if chunk_info:
+        idx, total = chunk_info
+        chunk_hint = f"\n[Trecho {idx} de {total} do material. Responda com base apenas neste trecho. Seja objetivo.]\n"
+    return build_educational_answer_messages(
+        question,
+        history_block,
+        subject_label,
+        context_block=context_block,
+        chunk_hint=chunk_hint,
     )
-    system_content = subject_instruction + system_content
-    return [
-        {"role": "system", "content": system_content},
-        {"role": "user", "content": user_content},
-    ]
 
 
 def _estimate_messages_tokens(messages: list) -> int:
     """Estima tokens totais de uma lista de mensagens."""
     total = 0
     for m in messages:
         if isinstance(m, dict) and "content" in m:
             total += _estimate_tokens(str(m["content"]))
     return total
 
@@ -478,38 +445,24 @@ def extract_topics_from_questions(questions: List[str]) -> List[str]:
     """
     if not questions or not GROQ_API_KEY:
         return [q[:40] + "…" if len(q) > 40 else q for q in questions] if questions else []
 
     try:
         from groq import Groq
         client = Groq(api_key=GROQ_API_KEY)
     except Exception:
         return [q[:40] + "…" if len(q) > 40 else q for q in questions]
 
-    numbered = "\n".join(f"{i+1}. {q[:200]}" for i, q in enumerate(questions))
-    system = (
-        "Você extrai o TÓPICO/ASSUNTO da dúvida de forma AMPLA e GERAL, não a pergunta exata. "
-        "Para cada pergunta, retorne o tema da dúvida em 2-6 palavras, como um professor categorizaria. "
-        "Exemplos: 'como calculo limites?' -> 'Cálculo de Limites'; 'E, integrais?' -> 'Cálculo de Integrais'; "
-        "'o que é aritmética?' -> 'O que é Aritmética'; 'me dá exemplos de derivadas' -> 'Exemplos de Derivadas'. "
-        "Use forma substantiva (Cálculo de X, O que são Y, Exemplos de Z). "
-        "Responda com os tópicos na MESMA ORDEM das perguntas, um por linha, sem numeração."
-    )
-    user = f"Perguntas dos estudantes:\n{numbered}\n\nListe os tópicos amplos, um por linha:"
-
     try:
         completion = client.chat.completions.create(
             model=GROQ_MODEL,
-            messages=[
-                {"role": "system", "content": system},
-                {"role": "user", "content": user},
-            ],
+            messages=build_analytics_topic_messages(questions),
             temperature=0.1,
             max_tokens=300,
         )
         text = completion.choices[0].message.content.strip()
         lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
         while len(lines) < len(questions):
             q = questions[len(lines)]
             lines.append(q[:40] + "…" if len(q) > 40 else q)
         return lines[: len(questions)]
     except Exception as exc:
diff --git a/apps/api/test_dok_service.py b/apps/api/test_dok_service.py
new file mode 100644
index 0000000..0df406a
--- /dev/null
+++ b/apps/api/test_dok_service.py
@@ -0,0 +1,49 @@
+import asyncio
+
+from app.services.dok_service import classify_dok
+
+
+def classify(text):
+    return asyncio.run(classify_dok(text, subject="CALCULO_I"))
+
+
+def test_dok_level_1_for_recall_definition(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+    result = classify("O que e uma derivada?")
+    assert result.level == 1
+    assert 0.0 <= result.confidence <= 1.0
+    assert result.source == "heuristic"
+
+
+def test_dok_level_2_for_explain_compare(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+    assert classify("Explique a diferenca entre limite e derivada").level == 2
+
+
+def test_dok_level_3_for_justify_analyze(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+    assert classify("Justifique por que esta funcao nao e continua").level == 3
+
+
+def test_dok_level_4_for_design_investigation(monkeypatch):
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", None)
+    assert classify("Crie uma investigacao comparando tres metodos numericos").level == 4
+
+
+class FakeClient:
+    pass
+
+
+def test_dok_uses_groq_json_when_available(monkeypatch):
+    async def fake_call(client, messages, temperature=0.1, max_tokens=120):
+        return '{"level": 3, "confidence": 0.91, "rationale": "analise"}'
+
+    monkeypatch.setattr("app.services.dok_service.GROQ_API_KEY", "key")
+    monkeypatch.setattr("app.services.dok_service._get_groq_client", lambda: FakeClient())
+    monkeypatch.setattr("app.services.dok_service._call_groq", fake_call)
+
+    result = asyncio.run(classify_dok("Analise o grafico"))
+
+    assert result.level == 3
+    assert result.confidence == 0.91
+    assert result.source == "groq"
