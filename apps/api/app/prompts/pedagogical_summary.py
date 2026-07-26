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
