# Final Branch Review Package After Fix

## Base
d3ed6a4

## Head
75547aaf86c3f7e02fb10a1e706043e0587c1d9f

## Commits
75547aa fix: stabilize learning progression metrics
672ef05 docs: clarify dok pipeline schema relationships
e382af5 docs: document dok learning pipeline
2689f97 fix: render theme-only chat metadata
61fcab5 feat: show dok metadata in chat ui
7e2fd76 fix: record chat pipeline token metrics
e8f993b feat: persist chat dok learning pipeline
b4d1503 feat: create students on sigaa login
d23723c fix: enforce cognitive progression dok levels
12cb7f2 feat: add cognitive progression analyzer
e910af2 feat: add dok classifier and prompt modules
27d4bac fix: validate dok level types
8805fe3 feat: add sqlite learning store
e956da4 docs: plan dok persistence progression implementation
a1aabe4 docs: define dok persistence progression design

## Stat
 apps/api/app/config.py                             |   4 +
 apps/api/app/main.py                               |   3 +
 apps/api/app/prompts/__init__.py                   |   1 +
 apps/api/app/prompts/analytics.py                  |  22 +
 apps/api/app/prompts/cognitive_progression.py      |  14 +
 apps/api/app/prompts/dok.py                        |  23 +
 apps/api/app/prompts/educational_answer.py         |  59 ++
 apps/api/app/routes/chat.py                        | 200 ++++-
 apps/api/app/schemas.py                            |   5 +
 .../app/services/cognitive_progression_service.py  |  78 ++
 apps/api/app/services/dok_service.py               |  72 ++
 apps/api/app/services/learning_store.py            | 270 +++++++
 apps/api/app/services/llm_service.py               |  93 +--
 apps/api/app/services/sigaa_login_service.py       |  17 +-
 apps/api/test_chat_learning_pipeline.py            | 175 +++++
 apps/api/test_cognitive_progression_service.py     | 113 +++
 apps/api/test_dok_service.py                       |  49 ++
 apps/api/test_learning_store.py                    | 216 ++++++
 apps/api/test_sigaa_sync_service.py                |   5 +-
 apps/api/test_student_login_persistence.py         |  39 +
 apps/web/src/pages/Analytics.tsx                   |   6 +-
 apps/web/src/pages/Chat.tsx                        |  42 +-
 docs/architecture/MONOREPO_STRUCTURE.md            |   1 +
 docs/architecture/dok_learning_pipeline.md         | 111 +++
 .../2026-07-23-dok-persistence-progression.md      | 837 +++++++++++++++++++++
 ...026-07-23-dok-persistence-progression-design.md | 197 +++++
 26 files changed, 2569 insertions(+), 83 deletions(-)

## Diff
diff --git a/apps/api/app/config.py b/apps/api/app/config.py
index ee97f02..bd295ff 100644
--- a/apps/api/app/config.py
+++ b/apps/api/app/config.py
@@ -16,20 +16,24 @@ if PROJECT_ROOT.name == "api" and PROJECT_ROOT.parent.name == "apps":
 
 def _resolve_project_path(raw: str) -> Path:
     path = Path(raw)
     return path if path.is_absolute() else (PROJECT_ROOT / path)
 
 
 # Diretórios
 DATA_DIR = _resolve_project_path(os.getenv("DATA_DIR", "data"))
 INDEX_DIR = DATA_DIR / "_indices"
 ARTICLES_DIR = _resolve_project_path(os.getenv("ARTICLES_DIR", "docs/articles"))
+LEARNING_DB_PATH = _resolve_project_path(
+    os.getenv("LEARNING_DB_PATH", str(DATA_DIR / "learning.sqlite3"))
+)
+LUMIA_VERSION = os.getenv("LUMIA_VERSION", "0.3.0")
 
 # RAG
 EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
 EMBEDDING_WORKERS = int(os.getenv("EMBEDDING_WORKERS", "0"))  # 0=auto (CPU count), 1=sequencial
 EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "128"))
 TOP_K = int(os.getenv("TOP_K", "5"))
 TOP_K_FINAL = int(os.getenv("TOP_K_FINAL", "3"))
 CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
 CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))
 MIN_SCORE_THRESHOLD = float(os.getenv("MIN_SCORE_THRESHOLD", "0.3"))
diff --git a/apps/api/app/main.py b/apps/api/app/main.py
index 154071a..c59af01 100644
--- a/apps/api/app/main.py
+++ b/apps/api/app/main.py
@@ -5,20 +5,21 @@ from pathlib import Path
 
 from fastapi import FastAPI
 from fastapi.middleware.cors import CORSMiddleware
 from fastapi.staticfiles import StaticFiles
 from fastapi.responses import FileResponse
 
 from app.config import ALLOWED_ORIGINS
 from app.routes import chat, health, admin, admin_tokens, sigaa
 from app.security import create_token, validate_path_component
 from app.schemas import SigaaLoginRequest, LoginResponse
+from app.services import learning_store
 from app.services.sigaa_login_service import run_sigaa_login
 from app.services.sigaa_login_service import _clean_arg as clean_sigaa_arg
 from app.services.token_service import _load_token_limits, _periodic_save
 
 # Configurar logging
 logging.basicConfig(
     level=logging.INFO,
     format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
 )
 logger = logging.getLogger(__name__)
@@ -40,20 +41,21 @@ app.add_middleware(
 # Routers
 app.include_router(health.router)
 app.include_router(chat.router)
 app.include_router(admin.router)
 app.include_router(admin_tokens.router)
 app.include_router(sigaa.router)
 
 
 @app.on_event("startup")
 async def startup():
+    learning_store.init_learning_store()
     _load_token_limits()
     asyncio.create_task(_periodic_save())
     # PrÃ©-carregar modelo de embeddings em background (evita ~2 min na 1Âª requisiÃ§Ã£o)
     def _preload_embeddings():
         try:
             from app.config import USE_CHROMADB, EMBEDDING_MODEL
             if USE_CHROMADB:
                 from app.core.vectorstore import _load_embedding_model
                 _load_embedding_model(EMBEDDING_MODEL)
                 logger.info("Modelo de embeddings prÃ©-carregado")
@@ -88,20 +90,21 @@ def sigaa_login(body: SigaaLoginRequest):
             mode="sync",
         )
     except Exception as e:
         logger.warning("Sync em background nÃ£o iniciado: %s", e)
 
     token = create_token(body.user_id)
     return LoginResponse(
         status="ok",
         token=token,
         user_id=body.user_id,
+        profile_id=result.get("profile_id"),
         user_name=user_name,
         role=role,
         subjects=courses,
     )
 
 
 # Static files e SPA fallback - por Ãºltimo para nÃ£o capturar rotas da API
 FRONTEND_DIST = PROJECT_ROOT / "apps" / "web" / "dist"
 if FRONTEND_DIST.exists():
     app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")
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
diff --git a/apps/api/app/routes/chat.py b/apps/api/app/routes/chat.py
index 816b999..5f97a15 100644
--- a/apps/api/app/routes/chat.py
+++ b/apps/api/app/routes/chat.py
@@ -1,28 +1,44 @@
 """Rotas de chat."""
 import asyncio
 import logging
+import time
 import uuid
 
 from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
 
 from app.schemas import (
     CreateChatRequest,
     MessageRequest,
     ChatResponse,
     ChatDetail,
     ChatSummary,
     MessageResponse,
     Hit,
 )
 from app.security import require_user_id, validate_path_component
-from app.services.llm_service import answer_with_groq, classify_prompt
+from app.config import LUMIA_VERSION
+from app.services.analytics_service import categorize_question
+from app.services.cognitive_progression_service import (
+    analyze_cognitive_progression,
+    build_dok_distribution,
+)
+from app.services.dok_service import classify_dok
+from app.services.learning_store import (
+    get_student,
+    list_student_interactions,
+    save_pipeline_metrics,
+    save_student_interaction,
+    save_student_learning_profile,
+    upsert_student,
+)
+from app.services.llm_service import _estimate_tokens, answer_with_groq, classify_prompt
 from app.services.questions_service import save_question
 from app.services.materials_service import list_subject_files as get_subject_files
 from app.services.rag_service import (
     ensure_store,
     search,
     get_chat,
     set_chat,
     list_chat_summaries,
     list_subjects,
     invalidate_user,
@@ -59,20 +75,85 @@ def _preindex_user(user_id: str) -> None:
     try:
         for subject in list_subjects(user_id):
             try:
                 ensure_store(user_id, subject)
             except Exception as exc:
                 logger.warning("Preindex falhou para %s: %s", subject, exc)
     except Exception as exc:
         logger.warning("Preindex falhou: %s", exc)
 
 
+def _get_or_create_student(user_id: str, subjects: list[str]) -> dict:
+    student = get_student(user_id)
+    if student is not None:
+        return student
+    return upsert_student(
+        student_id=user_id,
+        sigaa_user_id=user_id,
+        name=user_id,
+        role="student",
+        subjects=subjects,
+    )
+
+
+def _save_metrics(
+    trace_id: str,
+    user_id: str,
+    chat_id: str,
+    subject: str,
+    started_at: float,
+    processing_times: dict[str, float],
+    tokens: dict[str, int],
+    status: str,
+    model: str | None,
+) -> None:
+    try:
+        save_pipeline_metrics(
+            trace_id=trace_id,
+            student_id=user_id,
+            chat_id=chat_id,
+            subject=subject,
+            pipeline_times={"total": time.perf_counter() - started_at},
+            tokens=tokens,
+            processing_times=processing_times,
+            status=status,
+            model=model,
+            lumia_version=LUMIA_VERSION,
+        )
+    except Exception as exc:
+        logger.warning("Falha ao salvar metricas do pipeline: %s", exc)
+
+
+def _estimate_pipeline_tokens(
+    question: str,
+    history: list[dict[str, str]],
+    hits: list[dict],
+    answer: str,
+) -> dict[str, int]:
+    question_tokens = _estimate_tokens(question)
+    history_tokens = sum(
+        _estimate_tokens(str(message.get("content", "")))
+        for message in history
+    )
+    context_tokens = sum(_estimate_tokens(str(hit.get("text", ""))) for hit in hits)
+    prompt_tokens = question_tokens + history_tokens + context_tokens
+    answer_tokens = _estimate_tokens(answer)
+    return {
+        "question_tokens": question_tokens,
+        "history_tokens": history_tokens,
+        "context_tokens": context_tokens,
+        "prompt_tokens": prompt_tokens,
+        "answer_tokens": answer_tokens,
+        "total_tokens": prompt_tokens + answer_tokens,
+    }
+
+
 @router.post("/preindex")
 def preindex(
     background_tasks: BackgroundTasks,
     user_id: str = Depends(require_user_id),
 ):
     user_id = validate_path_component(user_id)
     background_tasks.add_task(_preindex_user, user_id)
     return {"status": "ok", "started": True}
 
 
@@ -154,20 +235,23 @@ def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)
     set_chat(user_id, chat_id, matching, [])
     return ChatResponse(chat_id=chat_id, subject=matching)
 
 
 @router.post("/chat/{chat_id}/message", response_model=MessageResponse)
 async def send_message(
     chat_id: str,
     body: MessageRequest,
     user_id: str = Depends(require_user_id),
 ):
+    started_at = time.perf_counter()
+    trace_id = str(uuid.uuid4())
+    processing_times: dict[str, float] = {}
     user_id = validate_path_component(user_id)
 
     can_use, msg = check_token_limit(user_id)
     if not can_use:
         raise HTTPException(status_code=429, detail=msg)
 
     chat = get_chat(user_id, chat_id)
     if not chat:
         raise HTTPException(status_code=404, detail="Chat nao encontrado")
 
@@ -183,60 +267,168 @@ async def send_message(
             detail="Acesso negado: você não tem acesso a esta matéria."
         )
 
     logger.info("Chat: processando mensagem para %s/%s", user_id, subject)
 
     user_msg = {"role": "user", "content": body.message}
     chat["messages"].append(user_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
     # Análise prévia: quick (saudação) vs rag (pergunta de conteúdo)
+    dok_started_at = time.perf_counter()
+    dok = await classify_dok(body.message, subject=subject)
+    processing_times["dok_classification"] = time.perf_counter() - dok_started_at
+    try:
+        theme = categorize_question(body.message)
+    except Exception as exc:
+        logger.warning("Falha ao categorizar pergunta: %s", exc)
+        theme = body.message[:80]
+
+    prompt_started_at = time.perf_counter()
     prompt_tipo, query_expandida = await classify_prompt(body.message, subject=subject)
+    processing_times["prompt_classification"] = time.perf_counter() - prompt_started_at
 
     if prompt_tipo == "quick":
         # Resposta rápida sem indexar/buscar
         hits = []
+        answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], quick_mode=True, subject=subject
         )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
         logger.info("Chat: resposta quick para %s (modelo: %s)", subject, model_used)
     else:
         # RAG: indexar e buscar com query expandida
         loop = asyncio.get_event_loop()
-        store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
-        logger.info("Chat: índice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
+        retrieval_started_at = time.perf_counter()
+        try:
+            store, meta = await loop.run_in_executor(None, lambda: ensure_store(user_id, subject))
+            logger.info("Chat: indice pronto para %s - %d chunks", subject, meta.get("chunks", 0))
 
-        hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
+            hits = await loop.run_in_executor(None, lambda: search(user_id, subject, query_expandida))
+        except Exception as exc:
+            processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
+            _save_metrics(
+                trace_id,
+                user_id,
+                chat_id,
+                subject,
+                started_at,
+                processing_times,
+                _estimate_pipeline_tokens(body.message, chat["messages"], [], ""),
+                "error",
+                None,
+            )
+            logger.exception("Chat: falha no RAG para %s: %s", subject, exc)
+            raise HTTPException(
+                status_code=500,
+                detail="Falha ao recuperar materiais da disciplina",
+            ) from exc
+        processing_times["retrieval"] = time.perf_counter() - retrieval_started_at
         logger.info("Chat: busca retornou %d hits para %s (query: %s)", len(hits), subject, query_expandida[:50])
+        answer_started_at = time.perf_counter()
         answer, log_msg, model_used = await answer_with_groq(
             body.message, hits, chat["messages"], subject=subject
         )
+        processing_times["answer_generation"] = time.perf_counter() - answer_started_at
+
+    try:
+        student = _get_or_create_student(user_id, allowed_subjects)
+    except Exception as exc:
+        logger.warning("Falha ao criar estudante para o chat: %s", exc)
+        student = None
+
+    tokens = _estimate_pipeline_tokens(body.message, chat["messages"], hits, answer)
 
     if model_used == "GROQ_ERROR":
+        _save_metrics(
+            trace_id,
+            user_id,
+            chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            "groq_error",
+            model_used,
+        )
         logger.warning("Chat: erro Groq para %s; retornando sem fallback", subject)
         return MessageResponse(
             answer=answer,
             hits=[],
             log=log_msg,
             model=model_used,
+            dok_level=dok.level,
+            dok_confidence=dok.confidence,
+            theme=theme,
+            trace_id=trace_id,
         )
 
     if prompt_tipo != "quick":
         try:
             save_question(user_id, subject, body.message, chat_id, answer)
         except Exception as exc:
             logger.warning("Falha ao salvar pergunta: %s", exc)
 
     assistant_msg = {"role": "assistant", "content": answer}
     chat["messages"].append(assistant_msg)
     set_chat(user_id, chat_id, subject, chat["messages"])
 
+    persistence_status = "success"
+    try:
+        if student is None:
+            student = _get_or_create_student(user_id, allowed_subjects)
+        save_student_interaction(
+            student_id=user_id,
+            profile_id=student["profile_id"],
+            chat_id=chat_id,
+            question=body.message,
+            answer=answer,
+            dok_level=dok.level,
+            dok_confidence=dok.confidence,
+            theme=theme,
+            subject=subject,
+            model=model_used,
+            lumia_version=LUMIA_VERSION,
+            trace_id=trace_id,
+        )
+        interactions = list_student_interactions(user_id)
+        cognitive_profile = analyze_cognitive_progression(interactions)
+        save_student_learning_profile(
+            student_id=user_id,
+            profile_id=student["profile_id"],
+            cognitive_profile=cognitive_profile,
+            dok_distribution=build_dok_distribution(interactions),
+            analysis_version=cognitive_profile["analysis_version"],
+            model=model_used,
+            lumia_version=LUMIA_VERSION,
+        )
+    except Exception as exc:
+        persistence_status = "persistence_error"
+        logger.warning("Falha ao persistir aprendizagem do chat: %s", exc)
+    finally:
+        _save_metrics(
+            trace_id,
+            user_id,
+            chat_id,
+            subject,
+            started_at,
+            processing_times,
+            tokens,
+            persistence_status,
+            model_used,
+        )
+
     logger.info("Chat: resposta enviada para %s (modelo: %s)", subject, model_used)
     increment_user_usage(user_id)
 
     hit_models = [Hit(text=h["text"], source=h["source"], score=h.get("score")) for h in hits]
     return MessageResponse(
         answer=answer,
         hits=hit_models,
         log=log_msg,
         model=model_used,
+        dok_level=dok.level,
+        dok_confidence=dok.confidence,
+        theme=theme,
+        trace_id=trace_id,
     )
diff --git a/apps/api/app/schemas.py b/apps/api/app/schemas.py
index 1427ed9..3f13d78 100644
--- a/apps/api/app/schemas.py
+++ b/apps/api/app/schemas.py
@@ -39,20 +39,24 @@ class Hit(BaseModel):
     text: str
     source: str
     score: float | None = None
 
 
 class MessageResponse(BaseModel):
     answer: str
     hits: List[Hit]
     log: str | None = None
     model: str = "FAISS"
+    dok_level: int | None = None
+    dok_confidence: float | None = None
+    theme: str | None = None
+    trace_id: str | None = None
 
 
 class UploadRequest(BaseModel):
     subject: str
     filename: str
     content: str
 
 
 class SigaaLoginRequest(BaseModel):
     user_id: str
@@ -77,20 +81,21 @@ class UserTokenStats(BaseModel):
     user_id: str
     daily_limit: int
     usage_today: int
     last_reset_date: str | None
 
 
 class LoginResponse(BaseModel):
     status: str = "ok"
     token: str
     user_id: str
+    profile_id: str | None = None
     user_name: str
     role: Literal["student", "teacher"] = "student"
     subjects: List[str]
 
 
 class TopQuestionAnalytics(BaseModel):
     question: str
     topic: str
     count: int
     category: str
diff --git a/apps/api/app/services/cognitive_progression_service.py b/apps/api/app/services/cognitive_progression_service.py
new file mode 100644
index 0000000..4cde460
--- /dev/null
+++ b/apps/api/app/services/cognitive_progression_service.py
@@ -0,0 +1,78 @@
+"""Deterministic cognitive progression summaries for stored DOK interactions."""
+
+import time
+
+
+_DOK_LEVELS = (1, 2, 3, 4)
+_ANALYSIS_VERSION = "cognitive_progression_v1"
+
+
+def _levels(interactions: list[dict]) -> list[int]:
+    levels = []
+    for interaction in interactions:
+        level = interaction["dok_level"]
+        if type(level) is not int or level not in _DOK_LEVELS:
+            raise ValueError("dok_level must be a non-boolean integer from 1 to 4")
+        levels.append(level)
+    return levels
+
+
+def build_dok_distribution(interactions: list[dict]) -> dict:
+    """Return counts and percentages for DOK levels one through four."""
+    levels = _levels(interactions)
+    counts = {str(level): levels.count(level) for level in _DOK_LEVELS}
+    total = len(levels)
+    percentages = {
+        str(level): round(counts[str(level)] * 100.0 / total, 2) if total else 0.0
+        for level in _DOK_LEVELS
+    }
+    return {"total": total, "counts": counts, "percentages": percentages}
+
+
+def _trend(levels: list[int]) -> str:
+    recent_levels = levels[-5:]
+    if len(recent_levels) < 3:
+        return "insufficient_data"
+
+    midpoint = len(recent_levels) // 2
+    first_half = recent_levels[:midpoint]
+    last_half = recent_levels[midpoint:]
+    difference = sum(last_half) / len(last_half) - sum(first_half) / len(first_half)
+    if difference >= 0.5:
+        return "upward"
+    if difference <= -0.5:
+        return "downward"
+    return "stable"
+
+
+def _observations(trend: str, dominant_level: int | None) -> list[str]:
+    observations = []
+    if dominant_level is not None:
+        observations.append(f"DOK {dominant_level} e o nivel mais frequente no historico analisado.")
+    if trend == "upward":
+        observations.append("As interacoes recentes indicam aumento na complexidade DOK.")
+    elif trend == "downward":
+        observations.append("As interacoes recentes indicam reducao na complexidade DOK.")
+    elif trend == "stable":
+        observations.append("As interacoes recentes indicam estabilidade na complexidade DOK.")
+    else:
+        observations.append("Mais interacoes sao necessarias para identificar uma tendencia DOK.")
+    return observations
+
+
+def analyze_cognitive_progression(interactions: list[dict]) -> dict:
+    """Summarize DOK distribution, dominant level, and recent progression."""
+    levels = _levels(interactions)
+    distribution = build_dok_distribution(interactions)
+    dominant_level = max(_DOK_LEVELS, key=lambda level: (distribution["counts"][str(level)], level)) if levels else None
+    trend = _trend(levels)
+
+    return {
+        "analysis_version": _ANALYSIS_VERSION,
+        "analyzed_at": time.time(),
+        "sample_size": len(levels),
+        "dominant_level": dominant_level,
+        "trend": trend,
+        "distribution": distribution,
+        "observations": _observations(trend, dominant_level),
+    }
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
diff --git a/apps/api/app/services/learning_store.py b/apps/api/app/services/learning_store.py
new file mode 100644
index 0000000..5e3bc31
--- /dev/null
+++ b/apps/api/app/services/learning_store.py
@@ -0,0 +1,270 @@
+import json
+import sqlite3
+import time
+import uuid
+from pathlib import Path
+
+from app.config import LEARNING_DB_PATH
+
+
+_db_path = Path(LEARNING_DB_PATH)
+
+
+def _connect() -> sqlite3.Connection:
+    _db_path.parent.mkdir(parents=True, exist_ok=True)
+    connection = sqlite3.connect(_db_path)
+    connection.row_factory = sqlite3.Row
+    return connection
+
+
+def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
+    return dict(row) if row is not None else None
+
+
+def _json(value: dict | list) -> str:
+    return json.dumps(value, ensure_ascii=False)
+
+
+def init_learning_store(db_path: Path | str | None = None) -> None:
+    global _db_path
+    if db_path is not None:
+        _db_path = Path(db_path)
+    with _connect() as connection:
+        connection.executescript(
+            """
+            CREATE TABLE IF NOT EXISTS students (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                sigaa_user_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL UNIQUE,
+                name TEXT NOT NULL,
+                role TEXT NOT NULL,
+                subjects_json TEXT NOT NULL,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE IF NOT EXISTS student_interactions (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                interaction_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                profile_id TEXT NOT NULL,
+                chat_id TEXT NOT NULL,
+                question TEXT NOT NULL,
+                answer TEXT NOT NULL,
+                dok_level INTEGER NOT NULL,
+                dok_confidence REAL NOT NULL,
+                theme TEXT,
+                subject TEXT,
+                timestamp REAL NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                trace_id TEXT
+            );
+            CREATE TABLE IF NOT EXISTS student_learning_profiles (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                student_id TEXT NOT NULL UNIQUE,
+                profile_id TEXT NOT NULL,
+                cognitive_profile_json TEXT NOT NULL,
+                dok_distribution_json TEXT NOT NULL,
+                analysis_version TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL,
+                updated_at REAL NOT NULL
+            );
+            CREATE TABLE IF NOT EXISTS pipeline_metrics (
+                id INTEGER PRIMARY KEY AUTOINCREMENT,
+                trace_id TEXT NOT NULL UNIQUE,
+                student_id TEXT NOT NULL,
+                chat_id TEXT,
+                subject TEXT,
+                pipeline_times_json TEXT NOT NULL,
+                tokens_json TEXT NOT NULL,
+                processing_times_json TEXT NOT NULL,
+                status TEXT NOT NULL,
+                model TEXT,
+                lumia_version TEXT,
+                created_at REAL NOT NULL
+            );
+            """
+        )
+
+
+def upsert_student(
+    student_id: str,
+    sigaa_user_id: str,
+    name: str,
+    role: str,
+    subjects: list[str],
+) -> dict:
+    now = time.time()
+    with _connect() as connection:
+        existing = connection.execute(
+            "SELECT profile_id FROM students WHERE student_id = ?", (student_id,)
+        ).fetchone()
+        profile_id = existing["profile_id"] if existing else str(uuid.uuid4())
+        connection.execute(
+            """
+            INSERT INTO students
+                (student_id, sigaa_user_id, profile_id, name, role, subjects_json,
+                 created_at, updated_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(student_id) DO UPDATE SET
+                sigaa_user_id = excluded.sigaa_user_id,
+                name = excluded.name,
+                role = excluded.role,
+                subjects_json = excluded.subjects_json,
+                updated_at = excluded.updated_at
+            """,
+            (student_id, sigaa_user_id, profile_id, name, role, _json(subjects), now, now),
+        )
+        return _row_to_dict(
+            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
+        )
+
+
+def get_student(student_id: str) -> dict | None:
+    with _connect() as connection:
+        return _row_to_dict(
+            connection.execute("SELECT * FROM students WHERE student_id = ?", (student_id,)).fetchone()
+        )
+
+
+def save_student_interaction(
+    student_id: str,
+    profile_id: str,
+    chat_id: str,
+    question: str,
+    answer: str,
+    dok_level: int,
+    dok_confidence: float,
+    theme: str | None,
+    subject: str | None,
+    model: str | None,
+    lumia_version: str | None,
+    trace_id: str | None,
+    timestamp: float | None = None,
+) -> dict:
+    if type(dok_level) is not int or dok_level not in {1, 2, 3, 4}:
+        raise ValueError("dok_level must be between 1 and 4")
+    confidence = max(0.0, min(1.0, float(dok_confidence)))
+    interaction_id = str(uuid.uuid4())
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO student_interactions
+                (interaction_id, student_id, profile_id, chat_id, question, answer,
+                 dok_level, dok_confidence, theme, subject, timestamp, model,
+                 lumia_version, trace_id)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+            """,
+            (interaction_id, student_id, profile_id, chat_id, question, answer, dok_level,
+             confidence, theme, subject, timestamp if timestamp is not None else time.time(),
+             model, lumia_version, trace_id),
+        )
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_interactions WHERE interaction_id = ?", (interaction_id,)
+            ).fetchone()
+        )
+
+
+def list_student_interactions(student_id: str, limit: int = 100) -> list[dict]:
+    with _connect() as connection:
+        rows = connection.execute(
+            """
+            SELECT * FROM (
+                SELECT *
+                FROM student_interactions
+                WHERE student_id = ?
+                ORDER BY timestamp DESC
+                LIMIT ?
+            )
+            ORDER BY timestamp ASC
+            """,
+            (student_id, max(0, limit)),
+        ).fetchall()
+        return [dict(row) for row in rows]
+
+
+def save_student_learning_profile(
+    student_id: str,
+    profile_id: str,
+    cognitive_profile: dict,
+    dok_distribution: dict,
+    analysis_version: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict:
+    now = time.time()
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO student_learning_profiles
+                (student_id, profile_id, cognitive_profile_json, dok_distribution_json,
+                 analysis_version, model, lumia_version, created_at, updated_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(student_id) DO UPDATE SET
+                profile_id = excluded.profile_id,
+                cognitive_profile_json = excluded.cognitive_profile_json,
+                dok_distribution_json = excluded.dok_distribution_json,
+                analysis_version = excluded.analysis_version,
+                model = excluded.model,
+                lumia_version = excluded.lumia_version,
+                updated_at = excluded.updated_at
+            """,
+            (student_id, profile_id, _json(cognitive_profile), _json(dok_distribution),
+             analysis_version, model, lumia_version, now, now),
+        )
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
+            ).fetchone()
+        )
+
+
+def get_student_learning_profile(student_id: str) -> dict | None:
+    with _connect() as connection:
+        return _row_to_dict(
+            connection.execute(
+                "SELECT * FROM student_learning_profiles WHERE student_id = ?", (student_id,)
+            ).fetchone()
+        )
+
+
+def save_pipeline_metrics(
+    trace_id: str,
+    student_id: str,
+    chat_id: str | None,
+    subject: str | None,
+    pipeline_times: dict,
+    tokens: dict,
+    processing_times: dict,
+    status: str,
+    model: str | None,
+    lumia_version: str | None,
+) -> dict:
+    with _connect() as connection:
+        connection.execute(
+            """
+            INSERT INTO pipeline_metrics
+                (trace_id, student_id, chat_id, subject, pipeline_times_json, tokens_json,
+                 processing_times_json, status, model, lumia_version, created_at)
+            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+            ON CONFLICT(trace_id) DO UPDATE SET
+                student_id = excluded.student_id,
+                chat_id = excluded.chat_id,
+                subject = excluded.subject,
+                pipeline_times_json = excluded.pipeline_times_json,
+                tokens_json = excluded.tokens_json,
+                processing_times_json = excluded.processing_times_json,
+                status = excluded.status,
+                model = excluded.model,
+                lumia_version = excluded.lumia_version
+            """,
+            (trace_id, student_id, chat_id, subject, _json(pipeline_times), _json(tokens),
+             _json(processing_times), status, model, lumia_version, time.time()),
+        )
+        return _row_to_dict(
+            connection.execute("SELECT * FROM pipeline_metrics WHERE trace_id = ?", (trace_id,)).fetchone()
+        )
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
diff --git a/apps/api/app/services/sigaa_login_service.py b/apps/api/app/services/sigaa_login_service.py
index f680a0b..c57ef61 100644
--- a/apps/api/app/services/sigaa_login_service.py
+++ b/apps/api/app/services/sigaa_login_service.py
@@ -4,20 +4,21 @@ import logging
 import os
 import re
 import subprocess
 from pathlib import Path
 from typing import Any, Dict
 
 from fastapi import HTTPException
 
 from app.config import DATA_DIR
 from app.schemas import SigaaLoginRequest
+from app.services import learning_store
 from app.services.materials_service import _normalize_subject_for_folder
 from app.services.rag_service import invalidate_user
 
 logger = logging.getLogger(__name__)
 
 _INVISIBLE_CHARS = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
 
 
 def _clean_arg(value: str | None) -> str:
     return (value or "").translate(_INVISIBLE_CHARS).strip()
@@ -157,11 +158,25 @@ def run_sigaa_login(body: SigaaLoginRequest, mode: str = "login") -> Dict[str, A
     invalidate_user(body.user_id)
 
     enrolled_path = DATA_DIR / _clean_arg(body.user_id) / "_enrolled.json"
     if enrolled_path.exists():
         try:
             enrolled = json.loads(enrolled_path.read_text(encoding="utf-8"))
             courses = [s for s in enrolled.get("subjects", []) if isinstance(s, str) and s.strip()]
         except (OSError, json.JSONDecodeError):
             pass
 
-    return {"user_name": user_name, "courses": courses, "role": role}
+    learning_store.init_learning_store()
+    student = learning_store.upsert_student(
+        student_id=body.user_id,
+        sigaa_user_id=username,
+        name=user_name,
+        role=role,
+        subjects=courses,
+    )
+
+    return {
+        "user_name": user_name,
+        "courses": courses,
+        "role": role,
+        "profile_id": student["profile_id"],
+    }
diff --git a/apps/api/test_chat_learning_pipeline.py b/apps/api/test_chat_learning_pipeline.py
new file mode 100644
index 0000000..898a1c2
--- /dev/null
+++ b/apps/api/test_chat_learning_pipeline.py
@@ -0,0 +1,175 @@
+import json
+import sqlite3
+
+from fastapi.testclient import TestClient
+
+from app.main import app
+from app.services import learning_store, rag_service
+from app.services.dok_service import DOKClassification
+
+
+def _prepare_chat(monkeypatch, tmp_path, create_student=True):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    if create_student:
+        learning_store.upsert_student(
+            student_id="alice",
+            sigaa_user_id="alice",
+            name="Alice",
+            role="student",
+            subjects=["CALCULO_I"],
+        )
+    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
+    monkeypatch.setattr(rag_service, "_chats", {})
+    rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])
+
+    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
+    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
+    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])
+
+    async def fake_classify_prompt(message, subject=None):
+        return "quick", message
+
+    async def fake_classify_dok(message, subject=None):
+        return DOKClassification(
+            level=1,
+            confidence=0.8,
+            rationale="deterministic test classification",
+            source="test",
+        )
+
+    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.routes.chat.classify_dok", fake_classify_dok)
+    return db_path
+
+
+def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    data = response.json()
+    assert data["dok_level"] == 1
+    assert data["dok_confidence"] > 0
+    assert data["trace_id"]
+
+    interactions = learning_store.list_student_interactions("alice")
+    assert len(interactions) == 1
+    assert interactions[0]["question"] == "O que e derivada?"
+
+    profile = learning_store.get_student_learning_profile("alice")
+    assert profile is not None
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select trace_id, status, pipeline_times_json, tokens_json, processing_times_json "
+            "from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == data["trace_id"]
+    assert row[1] == "success"
+    assert json.loads(row[2])["total"] >= 0
+    tokens = json.loads(row[3])
+    assert tokens["question_tokens"] > 0
+    assert tokens["answer_tokens"] > 0
+    assert tokens["total_tokens"] > 0
+    processing_times = json.loads(row[4])
+    assert processing_times["dok_classification"] >= 0
+    assert processing_times["prompt_classification"] >= 0
+    assert processing_times["answer_generation"] >= 0
+
+
+def test_chat_message_records_groq_error_metrics_and_returns_metadata(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path, create_student=False)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Servico indisponivel", "upstream failure", "GROQ_ERROR"
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    data = response.json()
+    assert data["dok_level"] == 1
+    assert data["trace_id"]
+    student = learning_store.get_student("alice")
+    assert student is not None
+    assert student["profile_id"]
+    assert json.loads(student["subjects_json"]) == ["CALCULO_I"]
+    assert learning_store.list_student_interactions("alice") == []
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select trace_id, status, pipeline_times_json from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == data["trace_id"]
+    assert row[1] == "groq_error"
+    assert json.loads(row[2])["total"] >= 0
+
+
+def test_chat_message_marks_metrics_when_learning_persistence_fails(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    def fail_interaction(**kwargs):
+        raise RuntimeError("database write failed")
+
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+    monkeypatch.setattr("app.routes.chat.save_student_interaction", fail_interaction)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    with sqlite3.connect(db_path) as connection:
+        status = connection.execute("select status from pipeline_metrics").fetchone()[0]
+    assert status == "persistence_error"
+
+
+def test_chat_message_records_metrics_when_rag_retrieval_fails(monkeypatch, tmp_path):
+    db_path = _prepare_chat(monkeypatch, tmp_path)
+
+    async def fake_classify_prompt(message, subject=None):
+        return "rag", message
+
+    def fail_ensure_store(user_id, subject):
+        raise RuntimeError("index unavailable")
+
+    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.routes.chat.ensure_store", fail_ensure_store)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "Explique integrais"},
+    )
+
+    assert response.status_code == 500
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select status, tokens_json, processing_times_json from pipeline_metrics"
+        ).fetchone()
+    assert row[0] == "error"
+    assert json.loads(row[1])["total_tokens"] > 0
+    assert "retrieval" in json.loads(row[2])
diff --git a/apps/api/test_cognitive_progression_service.py b/apps/api/test_cognitive_progression_service.py
new file mode 100644
index 0000000..fbc7db4
--- /dev/null
+++ b/apps/api/test_cognitive_progression_service.py
@@ -0,0 +1,113 @@
+import pytest
+
+from app.services.cognitive_progression_service import (
+    analyze_cognitive_progression,
+    build_dok_distribution,
+)
+
+
+def interaction(level):
+    return {"dok_level": level, "dok_confidence": 0.8}
+
+
+def test_build_dok_distribution_counts_and_percentages():
+    distribution = build_dok_distribution([
+        interaction(1),
+        interaction(2),
+        interaction(2),
+        interaction(3),
+    ])
+
+    assert distribution["total"] == 4
+    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
+    assert distribution["percentages"]["2"] == 50.0
+
+
+def test_analyzer_reports_dominant_level_and_recent_upward_trend():
+    result = analyze_cognitive_progression([
+        interaction(1),
+        interaction(1),
+        interaction(2),
+        interaction(3),
+        interaction(3),
+    ])
+
+    assert result["analysis_version"] == "cognitive_progression_v1"
+    assert result["dominant_level"] == 3
+    assert result["trend"] == "upward"
+    assert result["sample_size"] == 5
+    assert result["observations"]
+
+
+@pytest.mark.parametrize("level", [0, 5, "2.9", True, False])
+def test_invalid_dok_levels_are_rejected(level):
+    with pytest.raises(ValueError):
+        build_dok_distribution([interaction(level)])
+
+    with pytest.raises(ValueError):
+        analyze_cognitive_progression([interaction(level)])
+
+
+def test_empty_input_returns_empty_distribution_and_insufficient_data():
+    distribution = build_dok_distribution([])
+    result = analyze_cognitive_progression([])
+
+    assert distribution == {
+        "total": 0,
+        "counts": {"1": 0, "2": 0, "3": 0, "4": 0},
+        "percentages": {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0},
+    }
+    assert result["dominant_level"] is None
+    assert result["trend"] == "insufficient_data"
+
+
+def test_two_interactions_have_insufficient_data_for_trend():
+    result = analyze_cognitive_progression([interaction(1), interaction(4)])
+
+    assert result["trend"] == "insufficient_data"
+
+
+def test_analyzer_reports_downward_trend():
+    result = analyze_cognitive_progression([
+        interaction(4),
+        interaction(4),
+        interaction(3),
+        interaction(1),
+        interaction(1),
+    ])
+
+    assert result["trend"] == "downward"
+
+
+def test_analyzer_reports_stable_trend():
+    result = analyze_cognitive_progression([
+        interaction(4),
+        interaction(4),
+        interaction(4),
+        interaction(2),
+        interaction(3),
+        interaction(2),
+        interaction(3),
+        interaction(2),
+    ])
+
+    assert result["trend"] == "stable"
+
+
+def test_trend_uses_last_five_interactions_only():
+    result = analyze_cognitive_progression([
+        interaction(4),
+        interaction(4),
+        interaction(4),
+        interaction(4),
+        interaction(4),
+        interaction(1),
+        interaction(1),
+        interaction(2),
+        interaction(3),
+        interaction(4),
+    ])
+
+    assert result["trend"] == "upward"
+    assert "analyzed_at" in result
+    assert any("interacoes recentes" in observation.lower() for observation in result["observations"])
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
diff --git a/apps/api/test_learning_store.py b/apps/api/test_learning_store.py
new file mode 100644
index 0000000..e3a0aea
--- /dev/null
+++ b/apps/api/test_learning_store.py
@@ -0,0 +1,216 @@
+import json
+import sqlite3
+
+import pytest
+
+from app.services import learning_store
+
+
+def test_init_learning_store_creates_required_tables(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+
+    learning_store.init_learning_store(db_path)
+
+    with sqlite3.connect(db_path) as conn:
+        tables = {
+            row[0]
+            for row in conn.execute(
+                "select name from sqlite_master where type = 'table'"
+            ).fetchall()
+        }
+
+    assert {
+        "students",
+        "student_interactions",
+        "student_learning_profiles",
+        "pipeline_metrics",
+    }.issubset(tables)
+
+
+def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+
+    first = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice",
+        role="student",
+        subjects=["CALCULO_I"],
+    )
+    second = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice Silva",
+        role="student",
+        subjects=["CALCULO_I", "FISICA_I"],
+    )
+
+    assert first["profile_id"] == second["profile_id"]
+    assert second["name"] == "Alice Silva"
+    assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]
+
+
+def test_student_interaction_round_trips_and_orders_by_timestamp(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    first = learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="O que e derivada?",
+        answer="Derivada mede taxa de variacao.",
+        dok_level=1,
+        dok_confidence=0.82,
+        theme="Definicao de derivada",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-1",
+        timestamp=10,
+    )
+    learning_store.save_student_interaction(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        chat_id="chat-1",
+        question="Justifique a regra.",
+        answer="Porque...",
+        dok_level=3,
+        dok_confidence=1.4,
+        theme="Regra",
+        subject="CALCULO_I",
+        model="test-model",
+        lumia_version="test-version",
+        trace_id="trace-2",
+        timestamp=20,
+    )
+
+    interactions = learning_store.list_student_interactions("alice")
+
+    assert interactions[0]["interaction_id"] == first["interaction_id"]
+    assert interactions[0]["question"] == "O que e derivada?"
+    assert interactions[0]["dok_confidence"] == 0.82
+    assert interactions[1]["dok_confidence"] == 1.0
+
+
+def test_student_interactions_limit_uses_most_recent_rows_in_chronological_order(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    for index in range(105):
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id=student["profile_id"],
+            chat_id="chat-1",
+            question=f"Question {index}",
+            answer="Answer",
+            dok_level=(index % 4) + 1,
+            dok_confidence=0.5,
+            theme=None,
+            subject="CALCULO_I",
+            model="test-model",
+            lumia_version="test-version",
+            trace_id=f"trace-{index}",
+            timestamp=float(index),
+        )
+
+    interactions = learning_store.list_student_interactions("alice", limit=100)
+
+    assert len(interactions) == 100
+    assert interactions[0]["question"] == "Question 5"
+    assert interactions[-1]["question"] == "Question 104"
+    assert [item["timestamp"] for item in interactions] == sorted(
+        item["timestamp"] for item in interactions
+    )
+
+
+def test_student_interaction_rejects_invalid_dok_level(tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    try:
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id="profile",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=5,
+            dok_confidence=0.5,
+            theme=None,
+            subject=None,
+            model=None,
+            lumia_version=None,
+            trace_id=None,
+        )
+    except ValueError as error:
+        assert "dok_level" in str(error)
+    else:
+        raise AssertionError("invalid DOK level should be rejected")
+
+
+@pytest.mark.parametrize("dok_level", [1.0, True])
+def test_student_interaction_rejects_non_integer_dok_level(tmp_path, dok_level):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    with pytest.raises(ValueError, match="dok_level"):
+        learning_store.save_student_interaction(
+            student_id="alice",
+            profile_id="profile",
+            chat_id="chat-1",
+            question="Question",
+            answer="Answer",
+            dok_level=dok_level,
+            dok_confidence=0.5,
+            theme=None,
+            subject=None,
+            model=None,
+            lumia_version=None,
+            trace_id=None,
+        )
+
+
+def test_learning_profile_and_pipeline_metrics_round_trip_json(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+    student = learning_store.upsert_student(
+        "alice", "alice.sigaa", "Alice", "student", ["CALCULO_I"]
+    )
+
+    profile = learning_store.save_student_learning_profile(
+        student_id="alice",
+        profile_id=student["profile_id"],
+        cognitive_profile={"observations": ["progress"]},
+        dok_distribution={"counts": {"1": 2, "2": 1}},
+        analysis_version="cognitive_progression_v1",
+        model="test-model",
+        lumia_version="test-version",
+    )
+    metrics = learning_store.save_pipeline_metrics(
+        trace_id="trace-1",
+        student_id="alice",
+        chat_id="chat-1",
+        subject="CALCULO_I",
+        pipeline_times={"total": 1.2},
+        tokens={"prompt": 10},
+        processing_times={"retrieval": 0.2},
+        status="success",
+        model="test-model",
+        lumia_version="test-version",
+    )
+
+    assert json.loads(learning_store.get_student_learning_profile("alice")["cognitive_profile_json"]) == {
+        "observations": ["progress"]
+    }
+    assert json.loads(profile["dok_distribution_json"]) == {"counts": {"1": 2, "2": 1}}
+    with sqlite3.connect(db_path) as connection:
+        row = connection.execute(
+            "select pipeline_times_json, tokens_json, processing_times_json from pipeline_metrics"
+        ).fetchone()
+    assert json.loads(row[0]) == {"total": 1.2}
+    assert json.loads(row[1]) == {"prompt": 10}
+    assert json.loads(metrics["processing_times_json"]) == {"retrieval": 0.2}
diff --git a/apps/api/test_sigaa_sync_service.py b/apps/api/test_sigaa_sync_service.py
index 1b7c969..c892cde 100644
--- a/apps/api/test_sigaa_sync_service.py
+++ b/apps/api/test_sigaa_sync_service.py
@@ -39,21 +39,24 @@ def test_sigaa_login_passes_password_only_in_environment(monkeypatch):
     body = SigaaLoginRequest(
         user_id="20250000000",
         username="sigaa.user",
         password="secret-password",
         url="https://sigaa.ufpb.br",
         institution="UFPB",
     )
 
     result = sigaa_login_service.run_sigaa_login(body, mode="login")
 
-    assert result == {"user_name": "Teste", "courses": ["A", "B"], "role": "student"}
+    assert result["user_name"] == "Teste"
+    assert result["courses"] == ["A", "B"]
+    assert result["role"] == "student"
+    assert isinstance(result["profile_id"], str)
     assert captured["env"]["SIGAA_PASSWORD"] == "secret-password"
     assert captured["env"]["SIGAA_USERNAME"] == "sigaa.user"
     assert all("secret-password" not in arg for arg in captured["cmd"])
     assert not any(arg.startswith("--password=") for arg in captured["cmd"])
 
 
 def test_sigaa_login_parses_teacher_role(monkeypatch):
     def fake_run(cmd, **kwargs):
         return subprocess.CompletedProcess(
             cmd,
diff --git a/apps/api/test_student_login_persistence.py b/apps/api/test_student_login_persistence.py
new file mode 100644
index 0000000..2d00340
--- /dev/null
+++ b/apps/api/test_student_login_persistence.py
@@ -0,0 +1,39 @@
+import subprocess
+
+from app.schemas import SigaaLoginRequest
+from app.services import learning_store
+from app.services import sigaa_login_service
+
+
+def test_sigaa_login_creates_student_with_stable_profile_id(monkeypatch, tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    def fake_run(cmd, **kwargs):
+        return subprocess.CompletedProcess(
+            cmd,
+            0,
+            stdout="USER_NAME:Alice\nUSER_ROLE:student\nCOURSES:CALCULO I\n",
+            stderr="",
+        )
+
+    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
+    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
+    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
+    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)
+
+    body = SigaaLoginRequest(
+        user_id="alice",
+        username="alice.sigaa",
+        password="secret",
+        url="https://sigaa.ufpb.br",
+        institution="UFPB",
+    )
+
+    first = sigaa_login_service.run_sigaa_login(body, mode="login")
+    second = sigaa_login_service.run_sigaa_login(body, mode="login")
+    student = learning_store.get_student("alice")
+
+    assert first["profile_id"] == second["profile_id"]
+    assert student["student_id"] == "alice"
+    assert student["sigaa_user_id"] == "alice.sigaa"
+    assert student["name"] == "Alice"
diff --git a/apps/web/src/pages/Analytics.tsx b/apps/web/src/pages/Analytics.tsx
index 26e2941..e9ee788 100644
--- a/apps/web/src/pages/Analytics.tsx
+++ b/apps/web/src/pages/Analytics.tsx
@@ -224,22 +224,22 @@ const Analytics = () => {
         weekStart: p.week_start,
         weekEnd: p.week_end,
         count: p.count,
         mostFrequentQuestion: p.most_frequent_question ?? "",
         mostFrequentCount: p.most_frequent_count ?? 0,
       })) ?? [],
     [current]
   );
 
   return (
-    <div className="min-h-screen bg-background p-6">
-      <div className="max-w-5xl mx-auto space-y-6">
+    <div className="min-h-screen bg-background p-4 sm:p-6">
+      <div className="w-full max-w-5xl mx-auto space-y-6">
         <div className="flex items-center justify-between">
           <Button
             variant="ghost"
             size="sm"
             onClick={() => navigate("/dashboard")}
             className="flex items-center gap-2"
           >
             <ArrowLeft className="h-4 w-4" />
             Voltar
           </Button>
@@ -287,21 +287,21 @@ const Analytics = () => {
             </CardContent>
           </Card>
         ) : (
           <div className="space-y-6">
             {/* Seletores: matéria e período */}
             <div className="flex flex-wrap items-center gap-4">
               {data.subjects.length > 1 && (
                 <div className="flex items-center gap-2">
                   <span className="text-sm font-medium">Matéria:</span>
                   <Select value={selectedSubject} onValueChange={setSelectedSubject}>
-                    <SelectTrigger className="w-[280px]">
+                    <SelectTrigger className="w-full sm:w-[280px]">
                       <SelectValue placeholder="Selecione uma matéria" />
                     </SelectTrigger>
                     <SelectContent>
                       {data.subjects.map((s) => (
                         <SelectItem key={s.subject} value={s.subject}>
                           {s.subject.replace(/_/g, " ")}
                         </SelectItem>
                       ))}
                     </SelectContent>
                   </Select>
diff --git a/apps/web/src/pages/Chat.tsx b/apps/web/src/pages/Chat.tsx
index 1f6cb73..62b7d00 100644
--- a/apps/web/src/pages/Chat.tsx
+++ b/apps/web/src/pages/Chat.tsx
@@ -18,20 +18,24 @@ import {
   Sparkles,
 } from "lucide-react";
 
 interface Message {
   id: number;
   type: "user" | "ai";
   content: string;
   timestamp: Date;
   sources?: string[];
   model?: string; // Qual modelo de IA gerou a resposta
+  dokLevel?: number;
+  dokConfidence?: number;
+  theme?: string;
+  traceId?: string;
 }
 
 interface Material {
   id: number;
   nome: string;
   tipo: string;
 }
 
 interface UploadedFile {
   nome?: string;
@@ -64,20 +68,24 @@ interface ChatSummary {
 
 interface MessageResponse {
   answer: string;
   hits: Array<{
     text: string;
     source: string;
     score: number;
   }>;
   log?: string;
   model?: string; // Qual modelo de IA gerou a resposta
+  dok_level?: number;
+  dok_confidence?: number;
+  theme?: string;
+  trace_id?: string;
 }
 
 const buildWelcomeMessage = (displaySubjectName: string): Message => ({
   id: 1,
   type: "ai",
   content: `Olá! Sou o LumIA, assistente de **${displaySubjectName}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
   timestamp: new Date(),
 });
 
 const Chat = () => {
@@ -290,21 +298,25 @@ const Chat = () => {
 
       // Extrair fontes dos hits
       const sources = messageData.hits?.map(hit => hit.source) || [];
 
       const aiMessage: Message = {
         id: messages.length + 2,
         type: "ai",
         content: messageData.answer,
         timestamp: new Date(),
         sources: sources.length > 0 ? [...new Set(sources)] : undefined, // Remove duplicatas
-        model: messageData.model // Armazenar qual modelo foi usado
+        model: messageData.model, // Armazenar qual modelo foi usado
+        dokLevel: messageData.dok_level,
+        dokConfidence: messageData.dok_confidence,
+        theme: messageData.theme,
+        traceId: messageData.trace_id,
       };
 
       setMessages((prev) => [...prev, aiMessage]);
       await loadSubjectChats();
 
     } catch (error) {
       console.error("Erro ao enviar mensagem:", error);
 
       const errorMessage: Message = {
         id: messages.length + 2,
@@ -368,23 +380,23 @@ const Chat = () => {
                 <Sparkles className="h-3 w-3 mr-1" />
                 IA Ativa
               </>
             )}
           </Badge>
         </div>
       </header>
 
       <div className="flex-1 flex">
         {/* Sidebar de Materiais */}
-        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col">
+        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col overflow-hidden">
           {subjectChats.length > 0 && (
-            <div className="p-4 border-b border-border">
+            <div className="min-h-0 flex-1 overflow-y-auto p-4 border-b border-border">
               <h3 className="font-display font-semibold text-foreground">
                 Histórico desta matéria
               </h3>
               <div className="mt-3 space-y-2">
                 {subjectChats.map((chat) => (
                   <Link
                     key={chat.chat_id}
                     to={`/chat/${encodeURIComponent(chat.subject)}?chatId=${encodeURIComponent(chat.chat_id)}`}
                     className={`block rounded-md border p-3 transition-colors ${
                       chat.chat_id === existingChatId
@@ -504,21 +516,21 @@ const Chat = () => {
                         : "bg-ufpb-light-blue"
                     }`}
                   >
                     {message.type === "user" ? (
                       <User className="h-4 w-4 text-primary-foreground" />
                     ) : (
                       <Bot className="h-4 w-4 text-primary" />
                     )}
                   </div>
                   <div
-                    className={`max-w-[80%] rounded-2xl px-4 py-3 ${
+                    className={`max-w-[min(42rem,85%)] break-words rounded-2xl px-4 py-3 ${
                       message.type === "user"
                         ? "bg-primary text-primary-foreground rounded-tr-md"
                         : "bg-card border border-border rounded-tl-md shadow-sm"
                     }`}
                   >
                     {message.type === "ai" ? (
                       <MessageContent content={message.content} />
                     ) : (
                       <p className="text-sm whitespace-pre-wrap leading-relaxed">
                         {message.content}
@@ -536,20 +548,42 @@ const Chat = () => {
                               key={index}
                               variant="outline"
                               className="text-xs bg-muted/50"
                             >
                               {formatFileName(source)}
                             </Badge>
                           ))}
                         </div>
                       </div>
                     )}
+                    {message.type === "ai" && (message.dokLevel || message.theme || message.traceId) && (
+                      <div className="mt-3 flex flex-wrap gap-1.5">
+                        {message.dokLevel && (
+                          <Badge variant="secondary" className="text-xs">
+                            DOK {message.dokLevel}
+                            {typeof message.dokConfidence === "number"
+                              ? ` (${Math.round(message.dokConfidence * 100)}%)`
+                              : ""}
+                          </Badge>
+                        )}
+                        {message.theme && (
+                          <Badge variant="outline" className="text-xs">
+                            {message.theme}
+                          </Badge>
+                        )}
+                        {message.traceId && (
+                          <Badge variant="outline" className="text-xs font-mono">
+                            {message.traceId.slice(0, 8)}
+                          </Badge>
+                        )}
+                      </div>
+                    )}
                     <div className="flex items-center justify-between gap-2 mt-2">
                       <p
                         className={`text-xs ${
                           message.type === "user"
                             ? "text-primary-foreground/70"
                             : "text-muted-foreground"
                         }`}
                       >
                         {message.timestamp.toLocaleTimeString("pt-BR", {
                           hour: "2-digit",
diff --git a/docs/architecture/MONOREPO_STRUCTURE.md b/docs/architecture/MONOREPO_STRUCTURE.md
index bb00277..9068703 100644
--- a/docs/architecture/MONOREPO_STRUCTURE.md
+++ b/docs/architecture/MONOREPO_STRUCTURE.md
@@ -4,20 +4,21 @@
 
 Separar claramente frontend, backend e ferramentas operacionais, mantendo o fluxo atual de desenvolvimento.
 
 ## Mapa
 
 - `apps/api/app/routes`: camada HTTP (FastAPI)
 - `apps/api/app/services`: casos de uso e regras aplicacionais
 - `apps/api/app/core`: indexacao, chunking e vectorstore
 - `apps/web/src/pages`: telas
 - `tools/chroma`: operacao de dados de perguntas (backup, auditoria, limpeza e clusterizacao)
+- [Pipeline DOK e aprendizagem](dok_learning_pipeline.md): persistencia SQLite, progressao cognitiva e metricas do chat
 
 ## Fluxo principal
 
 1. Pergunta do aluno entra via `/chat/{id}/message`
 2. Pergunta e salva em `lumia_questions` (Chroma)
 3. Analytics consulta `lumia_questions` e gera top duvidas por cluster/frequencia
 4. Scripts em `tools/chroma` permitem manutencao e analise offline
 
 ## Compatibilidade
 
diff --git a/docs/architecture/dok_learning_pipeline.md b/docs/architecture/dok_learning_pipeline.md
new file mode 100644
index 0000000..67be7bf
--- /dev/null
+++ b/docs/architecture/dok_learning_pipeline.md
@@ -0,0 +1,111 @@
+# DOK Learning Pipeline
+
+## SQLite Persistence
+
+The learning store uses SQLite at `data/learning.sqlite3` by default. The path
+can be changed with `LEARNING_DB_PATH`. The store is initialized on API startup
+and uses JSON text columns for structured values such as subjects and analysis
+results.
+
+It contains four tables:
+
+- `students`: one row per student identity. `id` is the integer primary key;
+  `student_id` is unique; and `profile_id` is a unique, stable UUID generated
+  on first login. The row also stores the SIGAA user id, display name, role,
+  enrolled subjects, and timestamps.
+- `student_interactions`: one row per persisted chat answer. `id` is the
+  integer primary key and `interaction_id` is a unique UUID. `student_id` and
+  `profile_id` identify the student by application convention. The row stores
+  the question and answer, DOK level and confidence, theme, subject, model,
+  LumIA version, timestamp, chat id, and pipeline `trace_id`.
+- `student_learning_profiles`: the latest cognitive summary for a student.
+  `id` is the integer primary key and `student_id` is unique; together with
+  `profile_id`, these identify the current profile for that student. The row
+  stores the cognitive profile JSON, DOK distribution JSON, analysis version,
+  model, LumIA version, and timestamps. Its summary is calculated from the
+  student's `student_interactions` history.
+- `pipeline_metrics`: one row per pipeline trace. `id` is the integer primary
+  key and `trace_id` is unique. `student_id`, `chat_id`, and `subject` link the
+  execution to its student and chat context by application convention. The
+  row stores total and stage timing JSON, token metrics JSON, processing timing
+  JSON, status, model, LumIA version, and creation time.
+
+The schema does not declare SQLite `FOREIGN KEY` constraints. The links between
+`students`, `student_interactions`, `student_learning_profiles`, and
+`pipeline_metrics` are therefore application-level conventions maintained by
+the services and their shared identifiers, rather than database-enforced
+relationships.
+
+## SIGAA Login
+
+After SIGAA credentials are validated and courses are extracted, the login
+service creates or updates the local student record. First login generates a
+UUID `profile_id`; subsequent upserts for the same `student_id` preserve that
+value while refreshing the SIGAA id, name, role, and subjects. The login also
+creates normalized subject directories, writes `_enrolled.json`, invalidates
+the user's RAG caches, and returns `profile_id` in the login response.
+
+## Chat Pipeline
+
+For `POST /chat/{chat_id}/message`, the pipeline proceeds as follows:
+
+1. Generate a UUID `trace_id` and start timing the request.
+2. Classify the prompt as `quick` or `rag` and classify the question's DOK
+   level, confidence, and theme.
+3. For `quick`, generate an answer without retrieval. For `rag`, ensure the
+   subject index exists, retrieve relevant material, and generate an answer
+   with that context.
+4. Save non-quick questions to the existing `lumia_questions` ChromaDB
+   collection used by analytics.
+5. Ensure the student exists, persist the interaction in SQLite, analyze the
+   student's historical interactions, and persist the updated cognitive
+   profile and DOK distribution.
+6. Persist pipeline metrics keyed by `trace_id`, including stage timings,
+   processing timings, status, and token fields. The response returns the
+   answer, retrieval hits when applicable, model, DOK metadata, theme, and
+   `trace_id`.
+
+For a successfully persisted interaction, the same `trace_id` is returned in
+the API response and stored in both `student_interactions` and
+`pipeline_metrics`, linking the user-visible response to its learning record
+and execution metrics.
+
+The token fields are estimates calculated locally from text length by
+`_estimate_tokens`; they are not usage values reported by the LLM provider.
+They should therefore be used for approximate observability and budgeting,
+not as authoritative billing or provider-usage data. Metrics can also record
+`groq_error` or `persistence_error` status when those stages fail.
+
+The web chat stores and displays the returned DOK level, confidence, theme,
+and trace id as assistant-message metadata when available.
+
+## Cognitive Progression V1
+
+`cognitive_progression_v1` is deterministic and operates on a single
+student's stored DOK interactions. It produces:
+
+- a distribution for DOK 1 through DOK 4 with counts, percentages, and total;
+- the dominant level, selecting the highest level on a count tie;
+- a trend based on the average DOK level in the first and second portions of
+  the interaction history: `upward` or `downward` when the difference is at
+  least 0.5 in magnitude, otherwise `stable`;
+- observations describing the dominant level and trend. Fewer than three
+  interactions produce `insufficient_data` for the trend.
+
+The result is stored in `student_learning_profiles` as JSON. This version does
+not infer a clinical or diagnostic state and does not use an LLM for the
+calculation. The cognitive progression prompt module is reserved for future
+explanation workflows.
+
+## Operational Notes
+
+- `LEARNING_DB_PATH` overrides the default SQLite path. Relative paths resolve
+  from the project root.
+- `LUMIA_VERSION` defaults to `0.3.0` and is copied into interaction, profile,
+  and pipeline metric records for traceability.
+- ChromaDB remains the vector and question-analytics system. RAG document
+  collections are separate from the SQLite learning store, while
+  `lumia_questions` continues to receive non-quick questions for analytics,
+  clustering, backup, and maintenance. SQLite adds per-student learning and
+  pipeline observability; it does not replace the existing ChromaDB analytics
+  relationship.
diff --git a/docs/superpowers/plans/2026-07-23-dok-persistence-progression.md b/docs/superpowers/plans/2026-07-23-dok-persistence-progression.md
new file mode 100644
index 0000000..fe380f0
--- /dev/null
+++ b/docs/superpowers/plans/2026-07-23-dok-persistence-progression.md
@@ -0,0 +1,837 @@
+# DOK Persistence and Cognitive Progression Implementation Plan
+
+> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
+
+**Goal:** Implement DOK classification, SQLite learning persistence, first-version cognitive progression analysis, prompt separation, conservative UI updates, and architecture documentation.
+
+**Architecture:** Add a small SQLite persistence service with idempotent schema initialization and focused CRUD helpers. Keep the existing chat/RAG flow intact, then add DOK classification, student creation on SIGAA login, interaction/profile/metrics persistence, and optional response metadata. Prompt text moves into responsibility-specific modules while `llm_service.py` remains the integration layer.
+
+**Tech Stack:** FastAPI, Python standard `sqlite3`, Pydantic, pytest/unittest, Vite, React, TypeScript, Tailwind/shadcn, ChromaDB retained for existing question analytics.
+
+## Global Constraints
+
+- Branch: `feature/dok-persistence-progression`.
+- New persistence must use SQLite.
+- Do not replace existing ChromaDB analytics persistence.
+- Preserve existing chat, SIGAA login, token limits, RAG, and analytics behavior.
+- Do not include pre-existing local changes to `.env.example` or `token_limits.json` in commits.
+- DOK levels must be integers 1, 2, 3, or 4.
+- DOK confidence must be persisted as a float clamped to `0.0..1.0`.
+- `profile_id` must be a UUID generated once on first login and reused on subsequent logins.
+- LumIA version must come from FastAPI app version or a single backend helper, not hard-coded separately in each route.
+- Tests must be written and observed failing before production implementation.
+- Baseline known issue: full `python -m pytest apps/api -q` has 3 pre-existing SIGAA failures about space-normalized course names. Do not treat those as regressions unless the task touches that behavior.
+
+---
+
+### Task 1: SQLite Learning Store
+
+**Files:**
+- Create: `apps/api/app/services/learning_store.py`
+- Create: `apps/api/test_learning_store.py`
+- Modify: `apps/api/app/config.py`
+
+**Interfaces:**
+- Produces: `init_learning_store(db_path: Path | str | None = None) -> None`
+- Produces: `upsert_student(student_id: str, sigaa_user_id: str, name: str, role: str, subjects: list[str]) -> dict`
+- Produces: `get_student(student_id: str) -> dict | None`
+- Produces: `save_student_interaction(...) -> dict`
+- Produces: `list_student_interactions(student_id: str, limit: int = 100) -> list[dict]`
+- Produces: `save_student_learning_profile(...) -> dict`
+- Produces: `get_student_learning_profile(student_id: str) -> dict | None`
+- Produces: `save_pipeline_metrics(...) -> dict`
+
+- [ ] **Step 1: Write failing tests for schema and student upsert**
+
+Create `apps/api/test_learning_store.py` with:
+
+```python
+import json
+import sqlite3
+
+from app.services import learning_store
+
+
+def test_init_learning_store_creates_required_tables(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+
+    learning_store.init_learning_store(db_path)
+
+    with sqlite3.connect(db_path) as conn:
+        tables = {
+            row[0]
+            for row in conn.execute(
+                "select name from sqlite_master where type = 'table'"
+            ).fetchall()
+        }
+
+    assert {
+        "students",
+        "student_interactions",
+        "student_learning_profiles",
+        "pipeline_metrics",
+    }.issubset(tables)
+
+
+def test_upsert_student_generates_and_reuses_profile_id(tmp_path):
+    db_path = tmp_path / "learning.sqlite3"
+    learning_store.init_learning_store(db_path)
+
+    first = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice",
+        role="student",
+        subjects=["CALCULO_I"],
+    )
+    second = learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice.sigaa",
+        name="Alice Silva",
+        role="student",
+        subjects=["CALCULO_I", "FISICA_I"],
+    )
+
+    assert first["profile_id"] == second["profile_id"]
+    assert second["name"] == "Alice Silva"
+    assert json.loads(second["subjects_json"]) == ["CALCULO_I", "FISICA_I"]
+```
+
+- [ ] **Step 2: Run tests and verify RED**
+
+Run: `python -m pytest apps/api/test_learning_store.py -q`
+
+Expected: FAIL with import error or missing `learning_store`.
+
+- [ ] **Step 3: Add config path and minimal SQLite implementation**
+
+In `apps/api/app/config.py`, add:
+
+```python
+LEARNING_DB_PATH = _resolve_project_path(
+    os.getenv("LEARNING_DB_PATH", str(DATA_DIR / "learning.sqlite3"))
+)
+LUMIA_VERSION = os.getenv("LUMIA_VERSION", "0.3.0")
+```
+
+Create `apps/api/app/services/learning_store.py` using `sqlite3`, `json`, `time`, `uuid`, and `Path`. Implement module-global `_db_path`, `_connect()`, `_row_to_dict()`, `init_learning_store()`, and `upsert_student()`. Schema must include all columns from the design document.
+
+- [ ] **Step 4: Run tests and verify GREEN**
+
+Run: `python -m pytest apps/api/test_learning_store.py -q`
+
+Expected: PASS.
+
+- [ ] **Step 5: Write failing tests for interactions, profiles, and metrics**
+
+Append tests that call:
+
+```python
+interaction = learning_store.save_student_interaction(
+    student_id="alice",
+    profile_id=student["profile_id"],
+    chat_id="chat-1",
+    question="O que e derivada?",
+    answer="Derivada mede taxa de variacao.",
+    dok_level=1,
+    dok_confidence=0.82,
+    theme="Definicao de derivada",
+    subject="CALCULO_I",
+    model="test-model",
+    lumia_version="test-version",
+    trace_id="trace-1",
+)
+```
+
+Assert persisted fields round-trip through `list_student_interactions()`. Add profile and metrics assertions for JSON round-trip.
+
+- [ ] **Step 6: Run tests and verify RED**
+
+Run: `python -m pytest apps/api/test_learning_store.py -q`
+
+Expected: FAIL with missing persistence functions.
+
+- [ ] **Step 7: Implement remaining persistence helpers**
+
+Implement:
+
+```python
+def save_student_interaction(...): ...
+def list_student_interactions(student_id: str, limit: int = 100) -> list[dict]: ...
+def save_student_learning_profile(...): ...
+def get_student_learning_profile(student_id: str) -> dict | None: ...
+def save_pipeline_metrics(...): ...
+```
+
+Clamp `dok_confidence`, validate `dok_level in {1, 2, 3, 4}`, JSON serialize dictionaries with `ensure_ascii=False`, and order interactions by timestamp ascending for analyzer use.
+
+- [ ] **Step 8: Run focused tests**
+
+Run: `python -m pytest apps/api/test_learning_store.py -q`
+
+Expected: PASS.
+
+- [ ] **Step 9: Commit**
+
+Run:
+
+```bash
+git add apps/api/app/config.py apps/api/app/services/learning_store.py apps/api/test_learning_store.py
+git commit -m "feat: add sqlite learning store"
+```
+
+---
+
+### Task 2: DOK Classifier and Prompt Modules
+
+**Files:**
+- Create: `apps/api/app/prompts/__init__.py`
+- Create: `apps/api/app/prompts/dok.py`
+- Create: `apps/api/app/prompts/educational_answer.py`
+- Create: `apps/api/app/prompts/analytics.py`
+- Create: `apps/api/app/prompts/cognitive_progression.py`
+- Create: `apps/api/app/services/dok_service.py`
+- Create: `apps/api/test_dok_service.py`
+- Modify: `apps/api/app/services/llm_service.py`
+
+**Interfaces:**
+- Produces: `DOKClassification(level: int, confidence: float, rationale: str, source: str)`
+- Produces: `classify_dok(question: str, subject: str | None = None, client=None) -> DOKClassification`
+- Consumes: `llm_service._call_groq`, `llm_service._get_groq_client`, `GROQ_API_KEY`
+
+- [ ] **Step 1: Write failing DOK fallback tests**
+
+Create `apps/api/test_dok_service.py`:
+
+```python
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
+```
+
+- [ ] **Step 2: Run tests and verify RED**
+
+Run: `python -m pytest apps/api/test_dok_service.py -q`
+
+Expected: FAIL with missing module.
+
+- [ ] **Step 3: Implement prompt modules and heuristic DOK classifier**
+
+Add `apps/api/app/prompts/dok.py` with `build_dok_messages(question, subject)` returning system/user messages and JSON contract. Add prompt modules for educational answer, analytics, and cognitive progression by moving existing literal prompt text into named helpers/constants.
+
+Implement `dok_service.py` with local normalization and rule ordering DOK 4, then 3, then 2, then 1, defaulting to level 2 at confidence `0.45`.
+
+- [ ] **Step 4: Run DOK tests and verify GREEN**
+
+Run: `python -m pytest apps/api/test_dok_service.py -q`
+
+Expected: PASS.
+
+- [ ] **Step 5: Write failing Groq JSON parsing test**
+
+Append:
+
+```python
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
+```
+
+- [ ] **Step 6: Run test and verify RED**
+
+Run: `python -m pytest apps/api/test_dok_service.py::test_dok_uses_groq_json_when_available -q`
+
+Expected: FAIL because Groq path is not implemented.
+
+- [ ] **Step 7: Implement Groq path and prompt extraction in `llm_service.py`**
+
+Implement Groq JSON parsing in `classify_dok()`, with fallback to heuristic on any exception. Refactor `llm_service.py` to import prompt helpers from `app.prompts.educational_answer` and `app.prompts.analytics` while preserving function signatures and outputs.
+
+- [ ] **Step 8: Run focused tests**
+
+Run:
+
+```bash
+python -m pytest apps/api/test_dok_service.py apps/api/test_llm_groq_retry.py apps/api/test_analytics_categorization.py -q
+```
+
+Expected: PASS.
+
+- [ ] **Step 9: Commit**
+
+Run:
+
+```bash
+git add apps/api/app/prompts apps/api/app/services/dok_service.py apps/api/app/services/llm_service.py apps/api/test_dok_service.py
+git commit -m "feat: add dok classifier and prompt modules"
+```
+
+---
+
+### Task 3: Cognitive Progression Analyzer V1
+
+**Files:**
+- Create: `apps/api/app/services/cognitive_progression_service.py`
+- Create: `apps/api/test_cognitive_progression_service.py`
+
+**Interfaces:**
+- Consumes: interaction dictionaries from `learning_store.list_student_interactions()`
+- Produces: `analyze_cognitive_progression(interactions: list[dict]) -> dict`
+- Produces: `build_dok_distribution(interactions: list[dict]) -> dict`
+
+- [ ] **Step 1: Write failing analyzer tests**
+
+Create `apps/api/test_cognitive_progression_service.py`:
+
+```python
+from app.services.cognitive_progression_service import (
+    analyze_cognitive_progression,
+    build_dok_distribution,
+)
+
+
+def interaction(level):
+    return {"dok_level": level, "dok_confidence": 0.8}
+
+
+def test_build_dok_distribution_counts_and_percentages():
+    distribution = build_dok_distribution([
+        interaction(1),
+        interaction(2),
+        interaction(2),
+        interaction(3),
+    ])
+
+    assert distribution["total"] == 4
+    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
+    assert distribution["percentages"]["2"] == 50.0
+
+
+def test_analyzer_reports_dominant_level_and_recent_upward_trend():
+    result = analyze_cognitive_progression([
+        interaction(1),
+        interaction(1),
+        interaction(2),
+        interaction(3),
+        interaction(3),
+    ])
+
+    assert result["analysis_version"] == "cognitive_progression_v1"
+    assert result["dominant_level"] == 1 or result["dominant_level"] == 3
+    assert result["trend"] == "upward"
+    assert result["sample_size"] == 5
+    assert result["observations"]
+```
+
+- [ ] **Step 2: Run tests and verify RED**
+
+Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`
+
+Expected: FAIL with missing module.
+
+- [ ] **Step 3: Implement analyzer**
+
+Implement deterministic distribution and observations. Trend rules:
+
+- `insufficient_data` when fewer than 3 interactions.
+- `upward` when average of last half is at least `0.5` higher than first half.
+- `downward` when average of last half is at least `0.5` lower.
+- `stable` otherwise.
+
+Dominant level should select the highest count; on ties select the higher DOK level to avoid hiding progression.
+
+- [ ] **Step 4: Run analyzer tests**
+
+Run: `python -m pytest apps/api/test_cognitive_progression_service.py -q`
+
+Expected: PASS.
+
+- [ ] **Step 5: Commit**
+
+Run:
+
+```bash
+git add apps/api/app/services/cognitive_progression_service.py apps/api/test_cognitive_progression_service.py
+git commit -m "feat: add cognitive progression analyzer"
+```
+
+---
+
+### Task 4: SIGAA Student Creation
+
+**Files:**
+- Modify: `apps/api/app/main.py`
+- Modify: `apps/api/app/services/sigaa_login_service.py`
+- Modify: `apps/api/app/schemas.py`
+- Create or modify: `apps/api/test_student_login_persistence.py`
+
+**Interfaces:**
+- Consumes: `learning_store.upsert_student`
+- Produces: Login response includes optional `profile_id: str | None`
+
+- [ ] **Step 1: Write failing login persistence test**
+
+Create `apps/api/test_student_login_persistence.py`:
+
+```python
+import subprocess
+
+from app.schemas import SigaaLoginRequest
+from app.services import learning_store
+from app.services import sigaa_login_service
+
+
+def test_sigaa_login_creates_student_with_stable_profile_id(monkeypatch, tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+
+    def fake_run(cmd, **kwargs):
+        return subprocess.CompletedProcess(
+            cmd,
+            0,
+            stdout="USER_NAME:Alice\nUSER_ROLE:student\nCOURSES:CALCULO I\n",
+            stderr="",
+        )
+
+    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
+    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
+    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
+    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)
+
+    body = SigaaLoginRequest(
+        user_id="alice",
+        username="alice.sigaa",
+        password="secret",
+        url="https://sigaa.ufpb.br",
+        institution="UFPB",
+    )
+
+    first = sigaa_login_service.run_sigaa_login(body, mode="login")
+    second = sigaa_login_service.run_sigaa_login(body, mode="login")
+    student = learning_store.get_student("alice")
+
+    assert first["profile_id"] == second["profile_id"]
+    assert student["student_id"] == "alice"
+    assert student["sigaa_user_id"] == "alice.sigaa"
+    assert student["name"] == "Alice"
+```
+
+- [ ] **Step 2: Run test and verify RED**
+
+Run: `python -m pytest apps/api/test_student_login_persistence.py -q`
+
+Expected: FAIL because `profile_id` is not produced.
+
+- [ ] **Step 3: Integrate student upsert**
+
+In `sigaa_login_service.run_sigaa_login()`, after final enrolled courses are resolved, call:
+
+```python
+student = learning_store.upsert_student(
+    student_id=body.user_id,
+    sigaa_user_id=username,
+    name=user_name,
+    role=role,
+    subjects=courses,
+)
+```
+
+Return `profile_id=student["profile_id"]`.
+
+In `LoginResponse`, add `profile_id: str | None = None`.
+
+In `main.startup()`, call `learning_store.init_learning_store()`.
+
+In `sigaa_login()`, pass `profile_id=result.get("profile_id")` into `LoginResponse`.
+
+- [ ] **Step 4: Run focused login tests**
+
+Run:
+
+```bash
+python -m pytest apps/api/test_student_login_persistence.py -q
+```
+
+Expected: PASS.
+
+Run:
+
+```bash
+python -m pytest apps/api/test_sigaa_sync_service.py::test_sigaa_login_passes_password_only_in_environment -q
+```
+
+Expected: PASS.
+
+- [ ] **Step 5: Commit**
+
+Run:
+
+```bash
+git add apps/api/app/main.py apps/api/app/services/sigaa_login_service.py apps/api/app/schemas.py apps/api/test_student_login_persistence.py
+git commit -m "feat: create students on sigaa login"
+```
+
+---
+
+### Task 5: Chat Pipeline Persistence and Metrics
+
+**Files:**
+- Modify: `apps/api/app/routes/chat.py`
+- Modify: `apps/api/app/schemas.py`
+- Create: `apps/api/test_chat_learning_pipeline.py`
+
+**Interfaces:**
+- Consumes: `classify_dok`
+- Consumes: `learning_store.get_student`, `upsert_student`, `save_student_interaction`, `save_student_learning_profile`, `save_pipeline_metrics`, `list_student_interactions`
+- Consumes: `analyze_cognitive_progression`, `build_dok_distribution`
+- Produces: `MessageResponse` optional fields `dok_level`, `dok_confidence`, `theme`, `trace_id`
+
+- [ ] **Step 1: Write failing service-level chat persistence test**
+
+Create `apps/api/test_chat_learning_pipeline.py` with a lightweight route test using monkeypatches:
+
+```python
+from fastapi.testclient import TestClient
+
+from app.main import app
+from app.services import learning_store, rag_service
+
+
+def test_chat_message_persists_dok_interaction_profile_and_metrics(monkeypatch, tmp_path):
+    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
+    learning_store.upsert_student(
+        student_id="alice",
+        sigaa_user_id="alice",
+        name="Alice",
+        role="student",
+        subjects=["CALCULO_I"],
+    )
+    rag_service.DATA_DIR = tmp_path
+    rag_service._chats = {}
+    rag_service.set_chat("alice", "chat-1", "CALCULO_I", [])
+
+    monkeypatch.setattr("app.routes.chat.check_token_limit", lambda user_id: (True, "ok"))
+    monkeypatch.setattr("app.routes.chat.increment_user_usage", lambda user_id: None)
+    monkeypatch.setattr("app.routes.chat.list_subjects", lambda user_id: ["CALCULO_I"])
+
+    async def fake_classify_prompt(message, subject=None):
+        return "quick", message
+
+    async def fake_answer(question, hits, history, quick_mode=False, subject=None):
+        return "Resposta teste", None, "test-model"
+
+    monkeypatch.setattr("app.routes.chat.classify_prompt", fake_classify_prompt)
+    monkeypatch.setattr("app.routes.chat.answer_with_groq", fake_answer)
+
+    client = TestClient(app)
+    response = client.post(
+        "/chat/chat-1/message",
+        headers={"X-User-Id": "alice"},
+        json={"message": "O que e derivada?"},
+    )
+
+    assert response.status_code == 200
+    data = response.json()
+    assert data["dok_level"] == 1
+    assert data["dok_confidence"] > 0
+    assert data["trace_id"]
+
+    interactions = learning_store.list_student_interactions("alice")
+    assert len(interactions) == 1
+    assert interactions[0]["question"] == "O que e derivada?"
+
+    profile = learning_store.get_student_learning_profile("alice")
+    assert profile is not None
+```
+
+- [ ] **Step 2: Run test and verify RED**
+
+Run: `python -m pytest apps/api/test_chat_learning_pipeline.py -q`
+
+Expected: FAIL because response fields and persistence are missing.
+
+- [ ] **Step 3: Extend schema and chat route**
+
+In `MessageResponse`, add:
+
+```python
+dok_level: int | None = None
+dok_confidence: float | None = None
+theme: str | None = None
+trace_id: str | None = None
+```
+
+In `send_message`, generate `trace_id = str(uuid.uuid4())`, record timings with `time.perf_counter()`, call `classify_dok`, derive `theme` using `categorize_question` or a short truncation fallback, and persist interaction/profile/metrics after answer generation. On `GROQ_ERROR`, persist pipeline metrics with `status="groq_error"` and return metadata when available.
+
+Create a student lazily if `get_student(user_id)` returns `None`, using `upsert_student(student_id=user_id, sigaa_user_id=user_id, name=user_id, role="student", subjects=list_subjects(user_id))`.
+
+- [ ] **Step 4: Run focused chat pipeline test**
+
+Run: `python -m pytest apps/api/test_chat_learning_pipeline.py -q`
+
+Expected: PASS.
+
+- [ ] **Step 5: Run related backend tests**
+
+Run:
+
+```bash
+python -m pytest apps/api/test_chat_persistence.py apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_chat_learning_pipeline.py -q
+```
+
+Expected: PASS.
+
+- [ ] **Step 6: Commit**
+
+Run:
+
+```bash
+git add apps/api/app/routes/chat.py apps/api/app/schemas.py apps/api/test_chat_learning_pipeline.py
+git commit -m "feat: persist chat dok learning pipeline"
+```
+
+---
+
+### Task 6: Frontend Metadata and Conservative UX Updates
+
+**Files:**
+- Modify: `apps/web/src/pages/Chat.tsx`
+- Modify: `apps/web/src/pages/Analytics.tsx`
+
+**Interfaces:**
+- Consumes: optional `MessageResponse.dok_level`, `dok_confidence`, `theme`, `trace_id`
+
+- [ ] **Step 1: Update TypeScript types and message state**
+
+In `Chat.tsx`, extend `Message`:
+
+```ts
+dokLevel?: number;
+dokConfidence?: number;
+theme?: string;
+traceId?: string;
+```
+
+Extend `MessageResponse` with the matching snake_case response fields.
+
+- [ ] **Step 2: Display metadata without disrupting chat**
+
+When building `aiMessage`, map:
+
+```ts
+dokLevel: messageData.dok_level,
+dokConfidence: messageData.dok_confidence,
+theme: messageData.theme,
+traceId: messageData.trace_id,
+```
+
+In assistant messages, add compact badges after sources and before timestamp:
+
+```tsx
+{message.type === "ai" && (message.dokLevel || message.traceId) && (
+  <div className="mt-3 flex flex-wrap gap-1.5">
+    {message.dokLevel && (
+      <Badge variant="secondary" className="text-xs">
+        DOK {message.dokLevel}
+        {typeof message.dokConfidence === "number"
+          ? ` (${Math.round(message.dokConfidence * 100)}%)`
+          : ""}
+      </Badge>
+    )}
+    {message.theme && (
+      <Badge variant="outline" className="text-xs">
+        {message.theme}
+      </Badge>
+    )}
+    {message.traceId && (
+      <Badge variant="outline" className="text-xs font-mono">
+        {message.traceId.slice(0, 8)}
+      </Badge>
+    )}
+  </div>
+)}
+```
+
+- [ ] **Step 3: Improve responsiveness conservatively**
+
+Keep existing layout, but replace message bubble `max-w-[80%]` with `max-w-[min(42rem,85%)]`, ensure long words break with `break-words`, and make sidebar history scroll independently.
+
+- [ ] **Step 4: Analytics copy/layout cleanup**
+
+In `Analytics.tsx`, update descriptive text to mention DOK only if new API data is later added; do not invent data client-side. Keep build passing and avoid removing charts.
+
+- [ ] **Step 5: Run frontend build**
+
+Run: `npm --prefix apps/web run build`
+
+Expected: PASS.
+
+- [ ] **Step 6: Commit**
+
+Run:
+
+```bash
+git add apps/web/src/pages/Chat.tsx apps/web/src/pages/Analytics.tsx
+git commit -m "feat: show dok metadata in chat ui"
+```
+
+---
+
+### Task 7: Architecture Documentation
+
+**Files:**
+- Modify: `docs/architecture/MONOREPO_STRUCTURE.md`
+- Create: `docs/architecture/dok_learning_pipeline.md`
+
+**Interfaces:**
+- Documents new tables, DOK flow, progression analyzer, and pipeline metrics.
+
+- [ ] **Step 1: Create documentation file**
+
+Create `docs/architecture/dok_learning_pipeline.md` with sections:
+
+```markdown
+# DOK Learning Pipeline
+
+## SQLite Persistence
+
+Describe `data/learning.sqlite3` and the four tables.
+
+## SIGAA Login
+
+Describe first-login student creation and stable `profile_id`.
+
+## Chat Pipeline
+
+List trace id, prompt classification, DOK classification, RAG/quick answer, persistence, progression analysis, and metrics.
+
+## Cognitive Progression V1
+
+Describe deterministic distribution, dominant level, trend, and observations.
+
+## Operational Notes
+
+Describe `LEARNING_DB_PATH`, `LUMIA_VERSION`, and the existing ChromaDB analytics relationship.
+```
+
+- [ ] **Step 2: Link from architecture index**
+
+Add a bullet to `docs/architecture/MONOREPO_STRUCTURE.md` pointing to `dok_learning_pipeline.md`.
+
+- [ ] **Step 3: Run documentation sanity checks**
+
+Run:
+
+```bash
+git diff --check docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
+```
+
+Expected: no output.
+
+- [ ] **Step 4: Commit**
+
+Run:
+
+```bash
+git add docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
+git commit -m "docs: document dok learning pipeline"
+```
+
+---
+
+### Task 8: Final Verification and Review Fixes
+
+**Files:**
+- Modify only files required to fix final verification or review findings.
+
+**Interfaces:**
+- Consumes all previous tasks.
+
+- [ ] **Step 1: Run backend focused suite**
+
+Run:
+
+```bash
+python -m pytest apps/api/test_learning_store.py apps/api/test_dok_service.py apps/api/test_cognitive_progression_service.py apps/api/test_student_login_persistence.py apps/api/test_chat_learning_pipeline.py apps/api/test_chat_persistence.py apps/api/test_analytics_categorization.py apps/api/test_llm_groq_retry.py -q
+```
+
+Expected: PASS.
+
+- [ ] **Step 2: Run known broader backend suite**
+
+Run: `python -m pytest apps/api -q`
+
+Expected: all new tests pass. If the 3 known SIGAA course-name tests still fail with the same underscore-vs-space assertions, record as pre-existing. Any other failure must be fixed.
+
+- [ ] **Step 3: Run Node API tests**
+
+Run: `npm --prefix apps/api test`
+
+Expected: PASS.
+
+- [ ] **Step 4: Run frontend build**
+
+Run: `npm --prefix apps/web run build`
+
+Expected: PASS.
+
+- [ ] **Step 5: Inspect changed files**
+
+Run:
+
+```bash
+git status --short
+git log --oneline --decorate -8
+git diff --stat HEAD~7..HEAD
+```
+
+Expected: only intended files plus pre-existing uncommitted `.env.example` and `token_limits.json`.
+
+- [ ] **Step 6: Final commit if fixes were needed**
+
+If fixes were made after Task 7, commit:
+
+```bash
+git add <fixed-files>
+git commit -m "fix: stabilize dok learning pipeline"
+```
diff --git a/docs/superpowers/specs/2026-07-23-dok-persistence-progression-design.md b/docs/superpowers/specs/2026-07-23-dok-persistence-progression-design.md
new file mode 100644
index 0000000..e60254b
--- /dev/null
+++ b/docs/superpowers/specs/2026-07-23-dok-persistence-progression-design.md
@@ -0,0 +1,197 @@
+# DOK Persistence and Cognitive Progression Design
+
+## Goal
+
+Implement the DOK framework, SQLite-backed student learning persistence, first-version cognitive progression analysis, prompt responsibility separation, conservative UX improvements, and architecture documentation for LumIA.
+
+## Current Context
+
+LumIA is a FastAPI backend plus Vite/React frontend monorepo. The current chat flow lives in `apps/api/app/routes/chat.py`, calls prompt classification and Groq response generation through `apps/api/app/services/llm_service.py`, persists chat history as JSON under `data/_chats`, and persists analytics questions in ChromaDB through `apps/api/app/services/questions_service.py`.
+
+The SIGAA login flow lives in `apps/api/app/main.py` and `apps/api/app/services/sigaa_login_service.py`. Login currently validates credentials, extracts user name, role and courses, creates subject folders, writes `_enrolled.json`, invalidates RAG caches, and returns a JWT-backed `LoginResponse`.
+
+## Decisions
+
+- Add SQLite persistence for the new learning entities instead of extending ChromaDB or chat JSON files.
+- Keep ChromaDB question persistence for existing professor analytics compatibility.
+- Use SQL migrations implemented as idempotent `CREATE TABLE IF NOT EXISTS` statements, without adding an ORM.
+- Preserve existing API behavior and add optional response fields where useful.
+- Keep DOK classification deterministic in tests by providing a local fallback classifier.
+- Keep UX/UI changes conservative in this sprint: surface new DOK/trace metadata and improve layout responsiveness without rewriting the product shell.
+
+## Data Model
+
+### `students`
+
+Stores one row per authenticated SIGAA user.
+
+- `id`: internal SQLite integer primary key.
+- `student_id`: stable application user id, unique, derived from the login `user_id`.
+- `sigaa_user_id`: SIGAA username or login id when available.
+- `profile_id`: UUID generated on first login and never regenerated.
+- `name`: SIGAA display name.
+- `role`: `student` or `teacher`.
+- `subjects_json`: JSON array with enrolled subjects returned by SIGAA.
+- `created_at`: Unix timestamp.
+- `updated_at`: Unix timestamp.
+
+### `student_interactions`
+
+Stores each processed student question with classification and response metadata.
+
+- `id`: SQLite integer primary key.
+- `interaction_id`: UUID.
+- `student_id`: foreign key style reference to `students.student_id`.
+- `profile_id`: copied from `students.profile_id` for direct profile queries.
+- `chat_id`: chat id.
+- `question`: original student question.
+- `answer`: answer returned to the student.
+- `dok_level`: integer from 1 to 4.
+- `dok_confidence`: float from 0.0 to 1.0.
+- `theme`: short topic/category.
+- `subject`: discipline.
+- `timestamp`: Unix timestamp.
+- `model`: answer model used by the pipeline.
+- `lumia_version`: FastAPI app version or configured LumIA version.
+- `trace_id`: request/pipeline trace id.
+
+### `student_learning_profiles`
+
+Stores the latest cognitive profile analysis for each student profile.
+
+- `id`: SQLite integer primary key.
+- `student_id`: application user id.
+- `profile_id`: profile UUID.
+- `cognitive_profile_json`: JSON object with observations.
+- `dok_distribution_json`: JSON object with DOK counts and percentages.
+- `analysis_version`: version string, starting with `cognitive_progression_v1`.
+- `model`: model or analyzer that produced the profile.
+- `lumia_version`: LumIA version.
+- `created_at`: Unix timestamp.
+- `updated_at`: Unix timestamp.
+
+### `pipeline_metrics`
+
+Stores timing and execution metrics for each chat pipeline execution.
+
+- `id`: SQLite integer primary key.
+- `trace_id`: UUID trace id, unique.
+- `student_id`: application user id.
+- `chat_id`: chat id.
+- `subject`: discipline.
+- `pipeline_times_json`: JSON object keyed by stage.
+- `tokens_json`: JSON object with estimated prompt/context/answer tokens.
+- `processing_times_json`: JSON object for additional processing measurements.
+- `status`: `success`, `error`, or a specific terminal status such as `groq_error`.
+- `model`: answer model used by the pipeline.
+- `lumia_version`: LumIA version.
+- `created_at`: Unix timestamp.
+
+## DOK Classifier
+
+Create a dedicated DOK service that returns:
+
+```python
+@dataclass(frozen=True)
+class DOKClassification:
+    level: int
+    confidence: float
+    rationale: str
+    source: str
+```
+
+The classifier will prefer a Groq JSON prompt when available and fall back to local heuristics when Groq is disabled or errors. The fallback uses verbs and intent patterns:
+
+- DOK 1: recall, define, identify, list, "o que e".
+- DOK 2: explain, compare, summarize, apply a routine concept.
+- DOK 3: justify, analyze, evaluate, solve multi-step reasoning.
+- DOK 4: design, investigate, synthesize over extended work.
+
+Confidence is deterministic in fallback mode and clamped to `0.0..1.0`.
+
+## Prompt Architecture
+
+Split prompt responsibilities into dedicated modules:
+
+- `apps/api/app/prompts/dok.py`: DOK classification prompt and JSON contract.
+- `apps/api/app/prompts/educational_answer.py`: quick and RAG educational answer prompts.
+- `apps/api/app/prompts/analytics.py`: topic extraction and analytics prompts.
+- `apps/api/app/prompts/cognitive_progression.py`: cognitive progression observation prompt templates for future LLM-backed analysis.
+
+Existing behavior in `llm_service.py` remains the integration point, but prompt text should move out of the service into these modules.
+
+## Chat Pipeline Flow
+
+For each student message:
+
+1. Generate a `trace_id`.
+2. Load or create student record if missing.
+3. Append the user message to chat history as today.
+4. Classify prompt as `quick` or `rag`.
+5. Classify DOK.
+6. Run quick response or RAG indexing/search/answer path.
+7. Persist existing analytics question for non-quick prompts.
+8. Persist `student_interactions`.
+9. Run cognitive progression analyzer v1 against historical interactions.
+10. Persist latest `student_learning_profiles`.
+11. Persist `pipeline_metrics`, including failed terminal states.
+12. Return the existing answer shape plus optional `dok_level`, `dok_confidence`, `theme`, and `trace_id`.
+
+## Cognitive Progression Analyzer V1
+
+The first analyzer is deterministic and based on historical DOK classifications for a single student.
+
+It computes:
+
+- total interaction count.
+- DOK distribution by count and percentage.
+- dominant DOK level.
+- recent trend from the last five interactions.
+- basic observations in Portuguese.
+- analysis timestamp.
+
+The analyzer persists a JSON object in `student_learning_profiles.cognitive_profile_json` and the DOK distribution separately in `dok_distribution_json`.
+
+## UX/UI Scope
+
+Preserve all current functionality and avoid a broad redesign. The sprint UI work should:
+
+- Show DOK level/confidence and trace id subtly in assistant message metadata when returned by the API.
+- Keep the chat layout usable on mobile and desktop.
+- Improve scanability in analytics by adding DOK distribution where available, without removing existing charts.
+- Avoid large marketing-style sections or decorative redesigns.
+
+## Documentation
+
+Update architecture documentation to cover:
+
+- SQLite persistence and table structure.
+- SIGAA first-login student creation.
+- DOK classification flow.
+- Cognitive progression pipeline.
+- Pipeline metrics and trace id lifecycle.
+
+## Testing Strategy
+
+Use TDD for production behavior:
+
+- Unit tests for local DOK classification.
+- Unit tests for SQLite migrations and persistence functions.
+- Unit tests for SIGAA login creating or updating students.
+- Unit tests for cognitive progression analyzer v1.
+- Route-level tests or focused service tests for interaction and metrics persistence.
+- Frontend build verification for TypeScript regressions.
+
+Baseline observed before implementation:
+
+- `npm --prefix apps/web run build`: passes.
+- `npm --prefix apps/api test`: passes.
+- `python -m pytest apps/api -q`: 41 passed, 1 skipped, 3 failed in pre-existing SIGAA tests expecting subject names with spaces while current implementation persists normalized names with underscores.
+
+## Out of Scope
+
+- Replacing ChromaDB analytics.
+- Full ORM introduction.
+- Full UI redesign.
+- LLM-only cognitive profile generation.
+- Historical backfill for old ChromaDB-only questions.
