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
