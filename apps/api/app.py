import importlib
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
TOP_K = int(os.getenv("TOP_K", "3"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
ENABLE_BACKEND = os.getenv("ENABLE_BACKEND", "0") == "1"

def log_event(message: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    logs = st.session_state.setdefault("logs", [])
    logs.append(f"[{ts}] {message}")


def format_answer(question: str, hits: List[Dict[str, str]]) -> str:
    if not hits:
        return "Nao encontrei contexto nos documentos para responder. Adicione arquivos em data/ e clique em recarregar."
    lines = [f"Pergunta: {question}", "", "Contextos encontrados:"]
    for i, hit in enumerate(hits, start=1):
        lines.append(f"{i}. ({hit['source']}) score {hit['score']:.2f} -> {hit['text']}")
    lines.append("")
    lines.append("Resposta: baseado nos contextos acima.")
    return "\n".join(lines)


def build_groq_prompt(question: str, hits: List[Dict[str, str]], history: List[Dict[str, str]]) -> list:
    context_block = "\n\n".join([f"Fonte: {h['source']}\nTrecho: {h['text']}" for h in hits])
    history_block = "\n".join([f"{m['role']}: {m['content']}" for m in history[-6:]])
    user_content = f"""
Pergunta do usuario: {question}

Contexto recuperado:
{context_block if context_block else 'Nenhum contexto encontrado.'}

Historico recente:
{history_block}

Responda em portugues brasileiro. Seja direto e cordial.
"""
    system_content = (
        "Voce e o LumIA, assistente da UFPB. "
        "Se houver contexto fornecido, use-o para responder. "
        "Se nao houver contexto, responda de forma geral (conversa ou duvidas comuns), "
        "mas nao invente fatos especificos da UFPB sem base."
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def answer_with_groq(
    question: str, hits: List[Dict[str, str]], history: List[Dict[str, str]]
) -> Tuple[str, str | None]:
    if not GROQ_API_KEY:
        log_event("Groq desabilitado: sem GROQ_API_KEY")
        return format_answer(question, hits), "Groq desabilitado: defina GROQ_API_KEY no .env"
    try:
        from groq import Groq

        client = Groq(api_key=GROQ_API_KEY)
        messages = build_groq_prompt(question, hits, history)
        log_event("Enviando prompt para Groq")
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            temperature=0.3,
        )
        text = completion.choices[0].message.content.strip()
        if hits:
            fontes = ", ".join({h["source"] for h in hits})
            text += f"\n\nFontes: {fontes}"
        log_event("Resposta Groq recebida")
        return text, None
    except Exception as exc:
        fallback = format_answer(question, hits)
        log_event(f"Groq falhou: {exc}")
        return fallback, f"Groq falhou: {exc}. Usando resposta baseada no contexto bruto."


@st.cache_resource(show_spinner=False)
def get_backend_module():
    log_event("Importando modulo backend")
    return importlib.import_module("backend")


@st.cache_data(show_spinner=False)
def load_documents_cached(data_dir: Path) -> List[Dict[str, str]]:
    if not ENABLE_BACKEND:
        log_event("Backend desabilitado: pulando load_documents")
        return []
    backend = get_backend_module()
    log_event("Lendo documentos")
    return backend.load_documents(data_dir)


@st.cache_resource(show_spinner=False)
def build_store_cached():
    if not ENABLE_BACKEND:
        log_event("Backend desabilitado: pulando build_store")
        return None
    backend = get_backend_module()
    docs = load_documents_cached(DATA_DIR)
    log_event(f"Documentos carregados: {len(docs)}")
    store = backend.VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
    log_event("Construindo FAISS index")
    start = time.perf_counter()
    store.build(docs)
    log_event(f"Index pronto em {time.perf_counter() - start:.2f}s com {len(store.chunks)} chunks")
    return store, len(docs), len(store.chunks)


def reload_store() -> None:
    log_event("Recarregar index acionado")
    load_documents_cached.clear()
    build_store_cached.clear()
    st.session_state.pop("docs_count", None)
    st.session_state.pop("chunks_count", None)


def main() -> None:
    st.set_page_config(page_title="Chatbot UFPB", page_icon="chat")
    st.title("Chatbot UFPB com FAISS")
    log_event("UI iniciada")
    log_event(f"Backend {'habilitado' if ENABLE_BACKEND else 'desabilitado'}")

    with st.sidebar:
        st.subheader("Base de conhecimento")
        st.markdown(f"Diretorio: {DATA_DIR.resolve()}")
        st.metric("Docs", st.session_state.get("docs_count", 0))
        st.metric("Chunks", st.session_state.get("chunks_count", 0))
        st.button(
            "Recarregar index",
            on_click=reload_store,
            disabled=not ENABLE_BACKEND,
            help="Ative ENABLE_BACKEND=1 no .env para recarregar",
        )
        st.caption(
            "Coloque arquivos .txt ou .md em data/ e clique em recarregar para reindexar."
        )
        with st.expander("Logs de carregamento", expanded=False):
            logs = st.session_state.get("logs", [])
            st.text("\n".join(logs) if logs else "Sem logs ainda.")

    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": "Ola! Como posso ajudar?"}
        ]

    store = None
    if ENABLE_BACKEND:
        try:
            log_event("Iniciando carga da base")
            with st.spinner("Carregando base de conhecimento..."):
                store_info = build_store_cached()
                if store_info:
                    store, docs_count, chunks_count = store_info
                    st.session_state.docs_count = docs_count
                    st.session_state.chunks_count = chunks_count
                    log_event("Base carregada com sucesso")
        except Exception as exc:
            st.error(f"Erro ao carregar a base: {exc}")
            log_event(f"Erro ao carregar a base: {exc}")
            return
    else:
        log_event("Modo mock: backend desligado")

    st.write("Digite sua pergunta ou use um dos exemplos:")
    st.code("Exemplos: Qual o horario de atendimento? | Como faco minha matricula?", language="text")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    if prompt := st.chat_input("Digite sua mensagem"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        log_event("Mensagem do usuario recebida")
        with st.chat_message("user"):
            st.write(prompt)
        with st.chat_message("assistant"):
            placeholder = st.empty()
            if ENABLE_BACKEND and store:
                log_event("Buscando contexto no FAISS")
                hits = store.search(prompt, TOP_K)
                log_event(f"Contextos encontrados: {len(hits)}")
                answer, log_msg = answer_with_groq(
                    prompt, hits, st.session_state.messages
                )
            else:
                answer, log_msg = "Backend desabilitado para teste da interface.", None
            placeholder.write(answer)
            if log_msg:
                st.warning(log_msg)
            st.session_state.messages.append({"role": "assistant", "content": answer})
            log_event("Resposta exibida ao usuario")


if __name__ == "__main__":
    main()
