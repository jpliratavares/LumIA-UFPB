"""Aplicação FastAPI principal."""
import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.config import ALLOWED_ORIGINS
from app.routes import chat, health, admin, admin_tokens, sigaa
from app.security import create_token, validate_path_component
from app.schemas import SigaaLoginRequest, LoginResponse
from app.services.sigaa_login_service import run_sigaa_login
from app.services.token_service import _load_token_limits, _periodic_save

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="LumIA UFPB API", version="0.3.0")

# CORS - origens específicas (não *)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-User-Id", "X-Admin-User", "X-Admin-Pass"],
)

# Routers
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(admin_tokens.router)
app.include_router(sigaa.router)


@app.on_event("startup")
async def startup():
    _load_token_limits()
    asyncio.create_task(_periodic_save())
    # Pré-carregar modelo de embeddings em background (evita ~2 min na 1ª requisição)
    def _preload_embeddings():
        try:
            from app.config import USE_CHROMADB, EMBEDDING_MODEL
            if USE_CHROMADB:
                from app.core.vectorstore import _load_embedding_model
                _load_embedding_model(EMBEDDING_MODEL)
                logger.info("Modelo de embeddings pré-carregado")
        except Exception as e:
            logger.warning("Pré-carga de embeddings falhou: %s", e)
    asyncio.get_event_loop().run_in_executor(None, _preload_embeddings)
    logger.info("LumIA API iniciada")


@app.post("/sigaa/login", response_model=LoginResponse)
def sigaa_login(body: SigaaLoginRequest):
    """Login via SIGAA. Retorna JWT para uso nas requisições."""
    user_id = validate_path_component(body.user_id)
    body.user_id = user_id
    result = run_sigaa_login(body, mode="login")
    user_name = result["user_name"]
    courses = result["courses"]

    # Iniciar sync em background
    try:
        from sigaa_sync_service import sync_service
        sync_service.start_sync(
            body.user_id,
            body.username,
            body.password,
            body.url or "https://sigaa.ufpb.br",
            body.institution or "UFPB",
            mode="sync",
        )
    except Exception as e:
        logger.warning("Sync em background não iniciado: %s", e)

    token = create_token(body.user_id)
    return LoginResponse(
        status="ok",
        token=token,
        user_id=body.user_id,
        user_name=user_name,
        subjects=courses,
    )


# Static files e SPA fallback - por último para não capturar rotas da API
FRONTEND_DIST = Path(__file__).parent.parent / "frontend_novo" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{path:path}")
    def serve_spa(path: str):
        return FileResponse(str(FRONTEND_DIST / "index.html"))
else:
    logger.warning("Frontend dist não encontrado em %s", FRONTEND_DIST)
