import json
import asyncio
import hashlib
import json

from app.services import pedagogical_summary_service
from app.prompts import pedagogical_summary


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


def test_prompt_does_not_leak_raw_content_nested_under_allowed_keys():
    report = _report_data()
    report.update({
        "dok_trend": [{
            "interaction_id": "interaction-1",
            "timestamp": 1.0,
            "dok_level": 2,
            "dok_confidence": 0.8,
            "theme": "Entidades",
            "question": "Pergunta bruta dentro de dok_trend",
            "answer": "Resposta bruta dentro de dok_trend",
        }],
        "cognitive_profile": {
            "total_interactions": 2,
            "question": "Pergunta bruta dentro de cognitive_profile",
            "answer": "Resposta bruta dentro de cognitive_profile",
        },
    })
    report["student"].update({
        "question": "Pergunta bruta dentro de student",
        "answer": "Resposta bruta dentro de student",
    })
    report["subject"].update({
        "question": "Pergunta bruta dentro de subject",
        "answer": "Resposta bruta dentro de subject",
    })
    report["evidence"].update({
        "question": "Pergunta bruta dentro de evidence",
        "answer": "Resposta bruta dentro de evidence",
    })
    report["dok_distribution"].update({
        "question": "Pergunta bruta dentro de dok_distribution",
        "answer": "Resposta bruta dentro de dok_distribution",
    })
    report["themes"][0].update({
        "question": "Pergunta bruta dentro de themes",
        "answer": "Resposta bruta dentro de themes",
    })
    report["activity"][0].update({
        "question": "Pergunta bruta dentro de activity",
        "answer": "Resposta bruta dentro de activity",
    })
    report["alerts"] = [{
        "type": "mixed_dok_pattern",
        "severity": "medium",
        "message": "Padrao misto",
        "question": "Pergunta bruta dentro de alerts",
        "answer": "Resposta bruta dentro de alerts",
    }]

    messages = pedagogical_summary_service.build_pedagogical_summary_messages(report)
    payload = "\n".join(message["content"] for message in messages)

    for key in ("question", "answer"):
        assert f'"{key}"' not in payload
    assert "Pergunta bruta dentro" not in payload
    assert "Resposta bruta dentro" not in payload
    assert "mixed_dok_pattern" in payload
    assert "Entidades" in payload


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


def test_prompt_hash_covers_system_framing_and_sanitized_schema():
    expected_contract = {
        "payload_schema": pedagogical_summary.PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA,
        "payload_json_serialization": pedagogical_summary.PEDAGOGICAL_SUMMARY_JSON_SERIALIZATION,
        "role_layout": pedagogical_summary.PEDAGOGICAL_SUMMARY_ROLE_LAYOUT,
        "system_prompt": pedagogical_summary.PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT,
        "user_message_prefix": pedagogical_summary.PEDAGOGICAL_SUMMARY_USER_MESSAGE_PREFIX,
    }
    expected_hash = hashlib.sha256(
        json.dumps(expected_contract, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    assert pedagogical_summary.PEDAGOGICAL_SUMMARY_PROMPT_HASH == expected_hash
    assert pedagogical_summary.build_pedagogical_summary_prompt_hash(
        pedagogical_summary.PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT,
        "other framing",
        pedagogical_summary.PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA,
    ) != expected_hash
    assert pedagogical_summary.build_pedagogical_summary_prompt_hash(
        pedagogical_summary.PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT,
        pedagogical_summary.PEDAGOGICAL_SUMMARY_USER_MESSAGE_PREFIX,
        pedagogical_summary.PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA,
        role_layout=("user", "system"),
    ) != expected_hash


def test_generate_summary_without_llm_does_not_fabricate_report(monkeypatch):
    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "")

    result = pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    assert result["summary_text"] is None
    assert result["status"] == "llm_unavailable"


def test_generate_summary_works_inside_an_active_event_loop(monkeypatch):
    monkeypatch.setattr(pedagogical_summary_service, "GROQ_API_KEY", "")

    async def call_sync_api():
        return pedagogical_summary_service.generate_pedagogical_summary(_report_data())

    result = asyncio.run(call_sync_api())

    assert result["status"] == "llm_unavailable"
