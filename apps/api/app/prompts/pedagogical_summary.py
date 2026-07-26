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

PEDAGOGICAL_SUMMARY_PROMPT_HASH = hashlib.sha256(
    PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT.encode("utf-8")
).hexdigest()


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


def _summary_payload(report_data: dict) -> dict:
    return {
        "analytics_version": _scalar(report_data.get("analytics_version")),
        "student": _fields(report_data.get("student"), ("name",)),
        "subject": _fields(report_data.get("subject"), ("subject_key", "display_name", "sigaa_code", "class_section")),
        "period_days": _scalar(report_data.get("period_days")),
        "evidence": _fields(report_data.get("evidence"), ("source_interaction_count", "source_interaction_hash", "period_start", "period_end")),
        "dok_distribution": _fields(report_data.get("dok_distribution"), ("1", "2", "3", "4")),
        "dok_trend": _records(report_data.get("dok_trend"), ("timestamp", "dok_level", "dok_confidence", "theme")),
        "themes": _records(report_data.get("themes"), ("theme", "count", "average_dok", "average_confidence")),
        "activity": _records(report_data.get("activity"), ("date", "academic_interactions")),
        "cognitive_profile": _fields(report_data.get("cognitive_profile"), ("total_interactions", "average_dok", "high_dok_ratio", "low_dok_ratio")),
        "alerts": _records(report_data.get("alerts"), ("type", "severity", "message")),
    }


def build_pedagogical_summary_messages(report_data: dict) -> list[dict[str, str]]:
    payload = json.dumps(_summary_payload(report_data), ensure_ascii=False, sort_keys=True)
    return [
        {"role": "system", "content": PEDAGOGICAL_SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": f"Analytics estruturado:\n{payload}"},
    ]
