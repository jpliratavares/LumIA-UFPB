"""Serviço LLM com Groq assíncrono."""
import asyncio
import inspect
import json
import logging
import os
import unicodedata
from typing import Dict, List, Literal, Tuple

from app.config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    GROQ_MAX_CONTEXT_CHARS,
    GROQ_MAX_CHARS_PER_HIT,
    GROQ_MAX_TOKENS,
)
from app.prompts.analytics import build_analytics_topic_messages
from app.prompts.educational_answer import build_educational_answer_messages

# Aproximação: ~4 caracteres por token (pt-BR)
CHARS_PER_TOKEN = 4
HISTORY_MAX_MESSAGES = 20
HISTORY_MAX_CHARS = 6000
HISTORY_MAX_CHARS_PER_MESSAGE = 1200
GROQ_RETRY_MAX_ATTEMPTS = int(os.getenv("GROQ_RETRY_MAX_ATTEMPTS", "4"))
GROQ_RETRY_BASE_SECONDS = float(os.getenv("GROQ_RETRY_BASE_SECONDS", "1.0"))
GROQ_RETRY_MAX_SLEEP_SECONDS = float(os.getenv("GROQ_RETRY_MAX_SLEEP_SECONDS", "30.0"))

logger = logging.getLogger(__name__)

_groq_client = None

# Resultado da análise prévia do prompt
PromptTipo = Literal["quick", "rag"]


def _format_subject_for_prompt(subject: str | None) -> str:
    clean = (subject or "").replace("_", " ").strip()
    return clean or "disciplina atual"


def _normalize_text(value: str) -> str:
    without_accents = "".join(
        char
        for char in unicodedata.normalize("NFKD", value.lower())
        if not unicodedata.combining(char)
    )
    return " ".join(
        "".join(char if char.isalnum() else " " for char in without_accents).split()
    )


def _is_local_quick_prompt(question: str) -> bool:
    normalized = _normalize_text(question)
    if not normalized:
        return True

    quick_phrases = {
        "oi",
        "ola",
        "olá",
        "bom dia",
        "boa tarde",
        "boa noite",
        "valeu",
        "obrigado",
        "obrigada",
        "tchau",
        "quem e voce",
        "quem voce e",
        "o que voce e",
        "o que e voce",
        "o que sabe",
        "o que voce sabe",
        "o que voce faz",
        "como voce pode ajudar",
        "como pode me ajudar",
        "qual sua funcao",
    }
    if normalized in quick_phrases:
        return True

    quick_markers = (
        "quem e voce",
        "quem voce e",
        "o que voce sabe",
        "o que voce faz",
        "como voce pode ajudar",
        "como pode me ajudar",
        "qual sua funcao",
    )
    return any(marker in normalized for marker in quick_markers)


def _get_groq_client():
    global _groq_client
    if _groq_client is None and GROQ_API_KEY:
        try:
            from groq import AsyncGroq
            _groq_client = AsyncGroq(api_key=GROQ_API_KEY)
        except ImportError:
            logger.warning("groq package não suporta AsyncGroq, usando síncrono")
            from groq import Groq
            _groq_client = Groq(api_key=GROQ_API_KEY)
    return _groq_client


async def classify_prompt(question: str, subject: str | None = None) -> Tuple[PromptTipo, str]:
    """
    Análise prévia do prompt com LLM.
    Retorna (tipo, query_expandida):
    - tipo: "quick" = resposta rápida sem RAG (saudação, fora do escopo)
    - tipo: "rag" = precisa buscar nos materiais (pergunta de conteúdo)
    - query_expandida: termos-chave para busca mais eficiente (quando rag)
    """
    if _is_local_quick_prompt(question):
        return "quick", question

    if not GROQ_API_KEY:
        return "rag", question

    client = _get_groq_client()
    subject_label = _format_subject_for_prompt(subject)
    system = (
        "Você classifica mensagens de usuário para o LumIA (assistente acadêmico da UFPB). "
        "Responda APENAS com JSON: {\"tipo\": \"quick\" ou \"rag\", \"query\": \"texto\"}. "
        "quick = saudação, despedida, mensagem curta sem pergunta de conteúdo, fora do escopo. "
        "rag = pergunta sobre conceitos, definições, exercícios, conteúdo dos materiais da disciplina. "
        "Se rag: em \"query\" extraia os termos-chave e conceitos para busca (ex: \"o que é derivada\" -> \"derivada definição conceito\"). "
        "Se quick: query pode ser vazia ou a mensagem original."
    )
    system = (
        f"A conversa atual esta dentro da disciplina: {subject_label}. "
        "Se a mensagem for um tema curto que faz sentido na disciplina selecionada, classifique como rag. "
        "Inclua o nome da disciplina na query quando isso ajudar a remover ambiguidade. "
        + system
    )
    try:
        text = await _call_groq(
            client,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
            temperature=0.1,
            max_tokens=150,
        )
        # Extrair JSON da resposta (pode vir com markdown)
        if "```" in text:
            text = text.split("```")[1].replace("json", "").strip()
        data = json.loads(text)
        tipo = data.get("tipo", "rag")
        query_exp = data.get("query", question).strip() or question
        if tipo not in ("quick", "rag"):
            tipo = "rag"
        logger.info("Classificador: %s (query: %s)", tipo, (query_exp[:50] + "…") if query_exp and len(query_exp) > 50 else (query_exp or "-"))
        return tipo, query_exp
    except Exception as exc:
        logger.warning("Classificador falhou, usando RAG: %s", exc)
        if _is_local_quick_prompt(question):
            return "quick", question
        return "rag", question


def _estimate_tokens(text: str) -> int:
    """Estima tokens (~4 chars/token para pt-BR)."""
    if not text:
        return 0
    return max(1, len(text) // CHARS_PER_TOKEN)


def _truncate_for_groq(text: str, max_chars: int) -> str:
    """Trunca texto para caber no limite de tokens do Groq (~4 chars/token)."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "…"


def _build_history_block(history: List[Dict[str, str]]) -> str:
    """Monta um historico maior, respeitando um orcamento de caracteres."""
    selected: List[str] = []
    used = 0

    for message in reversed(history[-HISTORY_MAX_MESSAGES:]):
        role = message.get("role", "user")
        content = _truncate_for_groq(
            str(message.get("content", "")),
            HISTORY_MAX_CHARS_PER_MESSAGE,
        )
        line = f"{role}: {content}"
        line_len = len(line) + 1
        if selected and used + line_len > HISTORY_MAX_CHARS:
            break
        selected.append(line)
        used += line_len

    return "\n".join(reversed(selected))


def _split_hits_into_chunks(
    hits: List[Dict[str, str]],
    question: str,
    history: List[Dict[str, str]],
    subject: str | None = None,
    max_tokens: int = GROQ_MAX_TOKENS,
) -> List[List[Dict[str, str]]]:
    """
    Divide hits em blocos que cabem no limite de tokens.
    Cada bloco terá system + question + history + contexto dos hits do bloco.
    """
    history_block = _build_history_block(history)
    subject_label = _format_subject_for_prompt(subject)
    overhead = _estimate_tokens(
        f"Disciplina selecionada: {subject_label}\nPergunta do usuario: {question}\n\nHistorico recente:\n{history_block}\n\n"
        "Contexto recuperado:\n\nResponda em portugues brasileiro."
    )
    system_tokens = _estimate_tokens(
        "Você é o LumIA, assistente acadêmico da UFPB. Responda APENAS usando o contexto fornecido."
    )
    budget_per_chunk = max_tokens - overhead - system_tokens - 100  # margem

    chunks: List[List[Dict[str, str]]] = []
    current: List[Dict[str, str]] = []
    current_tokens = 0

    for h in hits:
        txt = _truncate_for_groq(h.get("text", ""), GROQ_MAX_CHARS_PER_HIT)
        block = f"Fonte: {h.get('source', '?')}\nTrecho: {txt}\n\n"
        hit_tokens = _estimate_tokens(block)
        if current_tokens + hit_tokens > budget_per_chunk and current:
            chunks.append(current)
            current = []
            current_tokens = 0
        current.append(h)
        current_tokens += hit_tokens

    if current:
        chunks.append(current)
    return chunks if chunks else [[]]


def build_groq_prompt(
    question: str,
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
        return build_educational_answer_messages(
            question, history_block, subject_label, quick_mode=True
        )

    parts = []
    budget = GROQ_MAX_CONTEXT_CHARS - len(question) - len(history_block) - 500
    per_hit = min(GROQ_MAX_CHARS_PER_HIT, max(200, budget // max(len(hits), 1)))
    for h in hits:
        txt = _truncate_for_groq(h.get("text", ""), per_hit)
        parts.append(f"Fonte: {h.get('source', '?')}\nTrecho: {txt}")
    context_block = "\n\n".join(parts)
    chunk_hint = ""
    if chunk_info:
        idx, total = chunk_info
        chunk_hint = f"\n[Trecho {idx} de {total} do material. Responda com base apenas neste trecho. Seja objetivo.]\n"
    return build_educational_answer_messages(
        question,
        history_block,
        subject_label,
        context_block=context_block,
        chunk_hint=chunk_hint,
    )


def _estimate_messages_tokens(messages: list) -> int:
    """Estima tokens totais de uma lista de mensagens."""
    total = 0
    for m in messages:
        if isinstance(m, dict) and "content" in m:
            total += _estimate_tokens(str(m["content"]))
    return total


def _response_headers(exc: Exception) -> dict:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    return dict(headers or {})


def _is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    response = getattr(exc, "response", None)
    response_status = getattr(response, "status_code", None)
    return status_code == 429 or response_status == 429 or "429" in str(exc)


def _retry_after_seconds(exc: Exception, attempt: int) -> float:
    headers = {str(k).lower(): v for k, v in _response_headers(exc).items()}
    raw_retry_after = headers.get("retry-after")
    if raw_retry_after:
        try:
            return min(float(raw_retry_after), GROQ_RETRY_MAX_SLEEP_SECONDS)
        except (TypeError, ValueError):
            pass

    backoff = GROQ_RETRY_BASE_SECONDS * (2 ** max(0, attempt - 1))
    return min(backoff, GROQ_RETRY_MAX_SLEEP_SECONDS)


async def _create_groq_completion(
    client,
    messages: list,
    temperature: float,
    max_tokens: int | None,
    response_format: dict | None = None,
    reasoning_effort: str | None = None,
):
    kwargs = {"model": GROQ_MODEL, "messages": messages, "temperature": temperature}
    if max_tokens is not None:
        kwargs["max_completion_tokens" if response_format is not None else "max_tokens"] = max_tokens
    if response_format is not None:
        kwargs["response_format"] = response_format
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    create = client.chat.completions.create
    if inspect.iscoroutinefunction(create):
        return await create(**kwargs)
    result = await asyncio.to_thread(create, **kwargs)
    return await result if inspect.isawaitable(result) else result


class GroqStructuredOutputError(ValueError):
    """A completion ended before producing usable structured content."""
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


async def _call_groq(
    client,
    messages: list,
    temperature: float = 0.3,
    max_tokens: int | None = None,
    *,
    response_format: dict | None = None,
    reasoning_effort: str | None = None,
) -> str:
    """Chama o Groq com retry transparente para 429."""
    for attempt in range(1, GROQ_RETRY_MAX_ATTEMPTS + 1):
        try:
            completion = await _create_groq_completion(
                client,
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **({"response_format": response_format, "reasoning_effort": reasoning_effort}
                   if response_format is not None else {}),
            )
            if response_format is not None:
                if not completion.choices:
                    raise GroqStructuredOutputError("empty")
                choice = completion.choices[0]
                if getattr(choice, "finish_reason", None) == "length":
                    raise GroqStructuredOutputError("length")
                if (getattr(choice, "finish_reason", None) == "content_filter"
                        or getattr(choice.message, "refusal", None)):
                    raise GroqStructuredOutputError("refusal")
                content = getattr(choice.message, "content", None)
                if not isinstance(content, str) or not content.strip():
                    raise GroqStructuredOutputError("empty")
                return content.strip()
            return completion.choices[0].message.content.strip()
        except Exception as exc:
            if not _is_rate_limit_error(exc) or attempt >= GROQ_RETRY_MAX_ATTEMPTS:
                raise
            sleep_seconds = _retry_after_seconds(exc, attempt)
            logger.info(
                "Groq rate limit (429). Retry %d/%d em %.2fs.",
                attempt + 1,
                GROQ_RETRY_MAX_ATTEMPTS,
                sleep_seconds,
            )
            await asyncio.sleep(sleep_seconds)

    raise RuntimeError("Groq retry loop exited unexpectedly")


async def answer_with_groq(
    question: str,
    hits: List[Dict[str, str]],
    history: List[Dict[str, str]],
    quick_mode: bool = False,
    subject: str | None = None,
) -> Tuple[str, str | None, str]:
    """Retorna (resposta, erro_msg, modelo_usado). Usa AsyncGroq quando disponível."""
    if not hits and not quick_mode:
        subject_label = _format_subject_for_prompt(subject)
        return (
            "Não encontrei informações nos materiais para essa pergunta. "
            f"Tente perguntar algo relacionado ao conteúdo de {subject_label}.",
            None,
            "FAISS",
        )
    if not GROQ_API_KEY:
        message = "Erro: Groq esta desabilitado. Configure GROQ_API_KEY para gerar respostas."
        return (
            message,
            "Groq desabilitado: defina GROQ_API_KEY no .env",
            "GROQ_ERROR",
        )

    client = _get_groq_client()

    try:
        if quick_mode:
            messages = build_groq_prompt(question, [], history, quick_mode=True, subject=subject)
            text = await _call_groq(client, messages)
            return text, None, GROQ_MODEL

        # Análise de tokens: se estourar, processar em blocos
        messages = build_groq_prompt(question, hits, history, subject=subject)
        estimated = _estimate_messages_tokens(messages)

        if estimated <= GROQ_MAX_TOKENS:
            # Cabe em uma única requisição
            text = await _call_groq(client, messages)
        else:
            # Chunking: dividir hits em blocos, processar cada um, concatenar
            chunks = _split_hits_into_chunks(hits, question, history, subject=subject)
            if not chunks or not any(chunks):
                text = await _call_groq(client, messages)
            else:
                parts = []
                for i, hit_group in enumerate(chunks):
                    if not hit_group:
                        continue
                    msgs = build_groq_prompt(
                        question, hit_group, history,
                        chunk_info=(i + 1, len(chunks)),
                        subject=subject,
                    )
                    part = await _call_groq(client, msgs)
                    parts.append(part)
                text = "\n\n".join(parts)
                logger.info("Resposta montada a partir de %d blocos (est. %d tokens)", len(chunks), estimated)

        if hits and not quick_mode:
            fontes = ", ".join({h["source"] for h in hits})
            text += f"\n\nFontes: {fontes}"
        return text, None, GROQ_MODEL
    except Exception as exc:
        logger.exception("Groq falhou: %s", exc)
        msg = "Erro: Groq falhou ao gerar a resposta. Verifique a chave, o modelo e os limites da API."
        return msg, f"Groq falhou: {exc}.", "GROQ_ERROR"


def extract_topics_from_questions(questions: List[str]) -> List[str]:
    """
    Extrai o tópico principal de cada pergunta via LLM (2-5 palavras).
    Retorna lista de tópicos na mesma ordem. Em caso de erro, retorna a pergunta truncada.
    """
    if not questions or not GROQ_API_KEY:
        return [q[:40] + "…" if len(q) > 40 else q for q in questions] if questions else []

    try:
        from groq import Groq
        client = Groq(api_key=GROQ_API_KEY)
    except Exception:
        return [q[:40] + "…" if len(q) > 40 else q for q in questions]

    try:
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=build_analytics_topic_messages(questions),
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
        logger.warning("Falha ao extrair tópicos: %s", exc)
        return [q[:40] + "…" if len(q) > 40 else q for q in questions]
