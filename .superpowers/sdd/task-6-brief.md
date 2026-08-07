### Task 6: LLM Pedagogical Summary from Structured JSON

**Files:**
- Create: `apps/api/app/prompts/pedagogical_summary.py`
- Create: `apps/api/app/services/pedagogical_summary_service.py`
- Test: `apps/api/test_pedagogical_summary_service.py`

**Interfaces:**
- Produces:
  - `PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"`
  - `PEDAGOGICAL_SUMMARY_PROMPT_HASH: str`
  - `build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]`
  - `generate_pedagogical_summary(report_data: dict) -> dict`

- [ ] **Step 1: Write failing summary tests**

Add `apps/api/test_pedagogical_summary_service.py`:

```python
import json

from app.services import pedagogical_summary_service


def _report_data():
    return {
        "student": {"profile_id": "profile-1", "student_id": "lucasllira87", "name": "Lucas"},
        "subject": {"subject_key": "MODELAGEM_DE_DADOS", "display_name": "Modelagem De Dados"},
        "evidence": {"source_interaction_count": 2, "source_interaction_hash": "hash"},
        "dok_distribution": {"1": 1, "2": 0, "3": 1, "4": 0},
        "themes": [{"theme": "Entidades", "count": 1, "average_dok": 1}],
        "activity": [{"date": "2026-07-25", "academic_interactions": 2}],
        "alerts": [],
        "raw_forbidden": {
            "question": "Esta pergunta bruta nao deve entrar no prompt",
            "answer": "Esta resposta bruta nao deve entrar no prompt",
        },
    }


def test_prompt_uses_sanitized_structured_analytics_json_only():
    messages = pedagogical_summary_service.build_pedagogical_summary_messages(_report_data())
    payload = "\n".join(message["content"] for message in messages)

    assert "dok_distribution" in payload
    assert "source_interaction_hash" in payload
    assert "Esta pergunta bruta nao deve entrar no prompt" not in payload
    assert "Esta resposta bruta nao deve entrar no prompt" not in payload


def test_generate_summary_returns_llm_provenance(monkeypatch):
    captured = {}

    async def fake_call(client, messages, temperature, max_tokens):
        captured["messages"] = messages
        return "Resumo pedagogico estruturado."

    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(pedagogical_summary_service, "_get_groq_client", lambda: object())
    monkeypatch.setattr(pedagogical_summary_service, "_call_groq", fake_call)

    result = pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    assert result["summary_text"] == "Resumo pedagogico estruturado."
    assert result["summary_model"]
    assert result["summary_prompt_version"] == "pedagogical_summary_prompt_v1"
    assert result["summary_prompt_hash"]
    assert captured["messages"]


def test_generate_summary_without_llm_does_not_fabricate_report(monkeypatch):
    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "")

    result = pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    assert result["summary_text"] is None
    assert result["status"] == "llm_unavailable"
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m pytest apps/api/test_pedagogical_summary_service.py -q`

Expected: FAIL because the modules do not exist.

- [ ] **Step 3: Implement prompt and service**

Create `apps/api/app/prompts/pedagogical_summary.py`:

```python
"""Prompt for Pedagogical Analytics V1 report summaries."""
import hashlib
import json


PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"

PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT = (
    "Voce escreve relatorios pedagogicos para docentes da LumIA. "
    "Use apenas o JSON estruturado recebido. "
    "Nao invente evidencias, nao cite conversas brutas e nao exponha RA como chave tecnica. "
    "Produza: 1) leitura cognitiva, 2) padroes DOK, 3) temas de atencao, "
    "4) recomendacoes pedagogicas acionaveis. "
    "Se houver pouca evidencia, diga explicitamente que a confianca analitica e limitada."
)

PEDAGOGICAL_SUMMARY_PROMPT_HASH = hashlib.sha256(
    PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT.encode("utf-8")
).hexdigest()


def _summary_payload(report_data: dict) -> dict:
    allowed_keys = {
        "analytics_version",
        "student",
        "subject",
        "period_days",
        "evidence",
        "dok_distribution",
        "dok_trend",
        "themes",
        "activity",
        "cognitive_profile",
        "alerts",
    }
    return {key: report_data[key] for key in allowed_keys if key in report_data}


def build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]:
    payload = json.dumps(_summary_payload(report_data), ensure_ascii=False, sort_keys=True)
    return [
        {"role": "system", "content": PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": f"Analytics estruturado:\n{payload}"},
    ]
```

Create `apps/api/app/services/pedagogical_summary_service.py`:

```python
"""LLM-backed pedagogical summary generation for Analytics V1."""
import asyncio
import logging

from app.config import GROQ_API_KEY, GROQ_MODEL
from app.prompts.pedagogical_summary import (
    PEDAGOGICAL_SUMMARY_PROMPT_HASH,
    PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
    build_pedagogical_summary_messages,
)
from app.services.llm_service import _call_groq, _get_groq_client

logger = logging.getLogger(__name__)


def _run_async(coro):
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    if loop.is_running():
        return asyncio.run(coro)
    return loop.run_until_complete(coro)


async def _generate_async(report_data: dict) -> dict:
    if not GROQ_API_KEY:
        return {
            "summary_text": None,
            "summary_model": None,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "llm_unavailable",
            "error_message": "GROQ_API_KEY not configured",
        }
    try:
        client = _get_groq_client()
        messages = build_pedagogical_summary_messages(report_data)
        text = await _call_groq(client, messages, temperature=0.2, max_tokens=900)
        return {
            "summary_text": text.strip(),
            "summary_model": GROQ_MODEL,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "success",
            "error_message": None,
        }
    except Exception as exc:
        logger.warning("Pedagogical summary generation failed: %s", exc)
        return {
            "summary_text": None,
            "summary_model": GROQ_MODEL,
            "summary_prompt_version": PEDAGOGICAL_SUMMARY_PROMPT_VERSION,
            "summary_prompt_hash": PEDAGOGICAL_SUMMARY_PROMPT_HASH,
            "status": "llm_error",
            "error_message": str(exc),
        }


def generate_pedagogical_summary(report_data: dict) -> dict:
    return _run_async(_generate_async(report_data))
```

- [ ] **Step 4: Run summary tests**

Run: `python -m pytest apps/api/test_pedagogical_summary_service.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/app/prompts/pedagogical_summary.py apps/api/app/services/pedagogical_summary_service.py apps/api/test_pedagogical_summary_service.py
git commit -m "feat: generate pedagogical summaries from structured analytics"
```

