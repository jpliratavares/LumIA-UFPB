"""LLM-backed pedagogical summary generation for Analytics V1."""
import asyncio
import logging
import threading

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
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    result = {}
    error = {}

    def run_in_thread():
        try:
            result["value"] = asyncio.run(coro)
        except BaseException as exc:
            error["exception"] = exc

    thread = threading.Thread(target=run_in_thread)
    thread.start()
    thread.join()
    if "exception" in error:
        raise error["exception"]
    return result["value"]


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
