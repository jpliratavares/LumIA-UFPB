"""AplicaÃ§Ã£o FastAPI principal."""
import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.config import ALLOWED_ORIGINS
from app.routes import chat, health, admin, admin_tokens, sigaa, analytics, benchmark
from app.security import create_token, validate_path_component
from app.schemas import SigaaLoginRequest, LoginResponse
from app.services import learning_store
from app.services.sigaa_login_service import run_sigaa_login
from app.services.sigaa_login_service import _clean_arg as clean_sigaa_arg
from app.services.token_service import _load_token_limits, _periodic_save

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if PROJECT_ROOT.name == "api" and PROJECT_ROOT.parent.name == "apps":
    PROJECT_ROOT = PROJECT_ROOT.parent.parent

app = FastAPI(title="LumIA UFPB API", version="0.3.0")

# CORS - origens especÃ­ficas (nÃ£o *)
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
app.include_router(analytics.router)
app.include_router(benchmark.router)


@app.on_event("startup")
async def startup():
    learning_store.init_learning_store()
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
        except Exception as e:
            logger.warning("PrÃ©-carga de embeddings falhou: %s", e)
    asyncio.get_event_loop().run_in_executor(None, _preload_embeddings)
    logger.info("LumIA API iniciada")


@app.post("/sigaa/login", response_model=LoginResponse)
def sigaa_login(body: SigaaLoginRequest):
    """Login via SIGAA. Retorna JWT para uso nas requisiÃ§Ãµes."""
    user_id = validate_path_component(body.user_id)
    body.username = clean_sigaa_arg(body.username)
    if user_id.casefold() != body.username.casefold():
        raise HTTPException(
            status_code=400,
            detail="user_id deve corresponder ao usuario autenticado no SIGAA",
        )
    # The SIGAA username is the authenticated identity used for storage and JWT claims.
    body.user_id = body.username
    body.url = clean_sigaa_arg(body.url) or "https://sigaa.ufpb.br"
    body.institution = clean_sigaa_arg(body.institution) or "UFPB"
    result = run_sigaa_login(body, mode="login")
    user_name = result["user_name"]
    courses = result["courses"]
    role = result.get("role", "student")

    # Iniciar sync em background apenas para logins SIGAA reais.
    if not result.get("dev_login"):
        try:
            from sigaa_sync_service import sync_service
            sync_service.start_sync(
                body.user_id,
                body.username,
                body.password,
                body.url,
                body.institution,
                mode="sync",
            )
        except Exception as e:
            logger.warning("Sync em background nÃ£o iniciado: %s", e)

    token = create_token(body.user_id)
    return LoginResponse(
        status="ok",
        token=token,
        user_id=body.user_id,
        profile_id=result.get("profile_id"),
        user_name=user_name,
        role=role,
        subjects=courses,
    )


# Static files e SPA fallback - por Ãºltimo para nÃ£o capturar rotas da API
FRONTEND_DIST = PROJECT_ROOT / "apps" / "web" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.middleware("http")
    async def serve_legacy_chat_page(request: Request, call_next):
        path = request.url.path
        if (
            request.method == "GET"
            and path.startswith("/chat/")
            and path.count("/") == 2
            and "text/html" in request.headers.get("accept", "")
        ):
            return FileResponse(str(FRONTEND_DIST / "index.html"), headers={"Vary": "Accept"})
        return await call_next(request)

    @app.get("/{path:path}")
    def serve_spa(path: str):
        return FileResponse(str(FRONTEND_DIST / "index.html"))
else:
    logger.warning("Frontend dist nÃ£o encontrado em %s", FRONTEND_DIST)
