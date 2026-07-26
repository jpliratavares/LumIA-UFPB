"""Prompt for Pedagogical Analytics V1 report summaries."""
import hashlib
import json
from collections.abc import Mapping


PEDAGOGICAL_SUMMARY_PROMPT_VERSION = "pedagogical_summary_prompt_v1"

PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT = (
    "Voce escreve relatorios pedagogicos para docentes da LumIA. "
    "Use apenas o JSON estruturado recebido. "
    "Nao invente evidencias, nao cite conversas brutas e nao exponha RA como chave tecnica. "
    "Produza: 1) leitura cognitiva, 2) padroes DOK, 3) temas de atencao, "
    "4) recomendacoes pedagogicas acionaveis. "
    "Se houver pouca evidencia, diga explicitamente que a confianca analitica e limitada."
)

PEDAGOGICAL_SUMMARY_USER_MESSAGE_PREFIX = "Analytics estruturado:\n"
PEDAGOGICAL_SUMMARY_ROLE_LAYOUT = ("system", "user")
PEDAGOGICAL_SUMMARY_JSON_SERIALIZATION = {
    "ensure_ascii": False,
    "sort_keys": True,
    "separators": (",", ":"),
}
PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA = {
    "root_scalars": ("analytics_version", "period_days", "dominant_dok_level"),
    "student": ("name",),
    "subject": ("subject_key", "subject_ref", "display_name", "sigaa_code", "class_section"),
    "evidence": ("source_interaction_count", "source_interaction_hash", "period_start", "period_end"),
    "dok_distribution": ("1", "2", "3", "4"),
    "dok_percentages": ("1", "2", "3", "4"),
    "cognitive_progression": ("label", "trend", "dominant_level", "sample_size"),
    "dok_trend": ("timestamp", "dok_level", "dok_confidence", "theme"),
    "themes": {
        "fields": ("theme", "count", "average_dok", "average_confidence", "last_access_at"),
        "dok_distribution": ("1", "2", "3", "4"),
        "dok_percentages": ("1", "2", "3", "4"),
    },
    "activity": ("date", "academic_interactions"),
    "activity_metrics": ("interaction_count", "frequency_per_week", "average_interval_hours", "last_activity_at"),
    "cognitive_profile": {
        "fields": ("total_interactions", "average_dok", "high_dok_ratio", "low_dok_ratio", "dominant_dok_level"),
        "dok_percentages": ("1", "2", "3", "4"),
    },
    "alerts": ("type", "severity", "message"),
}


def build_pedagogical_summary_prompt_hash(
    system_prompt: str,
    user_message_prefix: str,
    payload_schema: dict,
    *,
    role_layout: tuple[str, ...] = PEDAGOGICAL_SUMMARY_ROLE_LAYOUT,
    payload_json_serialization: dict = PEDAGOGICAL_SUMMARY_JSON_SERIALIZATION,
) -> str:
    contract = {
        "payload_schema": payload_schema,
        "payload_json_serialization": payload_json_serialization,
        "role_layout": role_layout,
        "system_prompt": system_prompt,
        "user_message_prefix": user_message_prefix,
    }
    return hashlib.sha256(
        json.dumps(contract, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


PEDAGOGICAL_SUMMARY_PROMPT_HASH = build_pedagogical_summary_prompt_hash(
    PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT,
    PEDAGOGICAL_SUMMARY_USER_MESSAGE_PREFIX,
    PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA,
)


def _scalar(value):
    return value if isinstance(value, (str, int, float, bool)) or value is None else None


def _fields(data, field_names: tuple[str, ...]) -> dict:
    if not isinstance(data, Mapping):
        return {}
    return {
        field: value
        for field in field_names
        if (value := _scalar(data.get(field))) is not None
    }


def _records(data, field_names: tuple[str, ...]) -> list[dict]:
    if not isinstance(data, list):
        return []
    return [_fields(record, field_names) for record in data if isinstance(record, Mapping)]


def _themes(data) -> list[dict]:
    if not isinstance(data, list):
        return []
    schema = PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["themes"]
    return [
        {
            **_fields(record, schema["fields"]),
            "dok_distribution": _fields(record.get("dok_distribution"), schema["dok_distribution"]),
            "dok_percentages": _fields(record.get("dok_percentages"), schema["dok_percentages"]),
        }
        for record in data
        if isinstance(record, Mapping)
    ]


def _summary_payload(report_data: dict) -> dict:
    return {
        "analytics_version": _scalar(report_data.get("analytics_version")),
        "student": _fields(report_data.get("student"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["student"]),
        "subject": _fields(report_data.get("subject"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["subject"]),
        "period_days": _scalar(report_data.get("period_days")),
        "evidence": _fields(report_data.get("evidence"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["evidence"]),
        "dok_distribution": _fields(report_data.get("dok_distribution"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["dok_distribution"]),
        "dok_percentages": _fields(report_data.get("dok_percentages"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["dok_percentages"]),
        "dominant_dok_level": _scalar(report_data.get("dominant_dok_level")),
        "cognitive_progression": _fields(report_data.get("cognitive_progression"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["cognitive_progression"]),
        "dok_trend": _records(report_data.get("dok_trend"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["dok_trend"]),
        "themes": _themes(report_data.get("themes")),
        "activity": _records(report_data.get("activity"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["activity"]),
        "activity_metrics": _fields(report_data.get("activity_metrics"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["activity_metrics"]),
        "cognitive_profile": {
            **_fields(report_data.get("cognitive_profile"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["cognitive_profile"]["fields"]),
            "dok_percentages": _fields(
                (report_data.get("cognitive_profile") or {}).get("dok_percentages"),
                PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["cognitive_profile"]["dok_percentages"],
            ),
        },
        "alerts": _records(report_data.get("alerts"), PEDAGOGICAL_SUMMARY_PAYLOAD_SCHEMA["alerts"]),
    }


def build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]:
    payload = json.dumps(_summary_payload(report_data), **PEDAGOGICAL_SUMMARY_JSON_SERIALIZATION)
    system_role, user_role = PEDAGOGICAL_SUMMARY_ROLE_LAYOUT
    return [
        {"role": system_role, "content": PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT},
        {"role": user_role, "content": f"{PEDAGOGICAL_SUMMARY_USER_MESSAGE_PREFIX}{payload}"},
    ]
