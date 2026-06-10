"""Configuração centralizada da aplicação."""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

# Raiz do projeto (compatível com monorepo apps/api/app)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if PROJECT_ROOT.name == "api" and PROJECT_ROOT.parent.name == "apps":
    PROJECT_ROOT = PROJECT_ROOT.parent.parent


def _resolve_project_path(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (PROJECT_ROOT / path)


# Diretórios
DATA_DIR = _resolve_project_path(os.getenv("DATA_DIR", "data"))
INDEX_DIR = DATA_DIR / "_indices"
ARTICLES_DIR = _resolve_project_path(os.getenv("ARTICLES_DIR", "docs/articles"))

# RAG
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
EMBEDDING_WORKERS = int(os.getenv("EMBEDDING_WORKERS", "0"))  # 0=auto (CPU count), 1=sequencial
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "128"))
TOP_K = int(os.getenv("TOP_K", "5"))
TOP_K_FINAL = int(os.getenv("TOP_K_FINAL", "3"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))
MIN_SCORE_THRESHOLD = float(os.getenv("MIN_SCORE_THRESHOLD", "0.3"))
# Acima deste número de chunks, usa indexação sob demanda (BM25 → embed só relevantes)
LAZY_INDEX_THRESHOLD = int(os.getenv("LAZY_INDEX_THRESHOLD", "150"))
LAZY_TOP_K = int(os.getenv("LAZY_TOP_K", "30"))  # Chunks a embedar por pergunta

# LLM
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama3-8b-8192")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
# Limite de tokens por request (Groq on_demand ~6000)
GROQ_MAX_TOKENS = int(os.getenv("GROQ_MAX_TOKENS", "5500"))
# Fallback: limite de caracteres (~4 chars/token)
GROQ_MAX_CONTEXT_CHARS = int(os.getenv("GROQ_MAX_CONTEXT_CHARS", "18000"))
GROQ_MAX_CHARS_PER_HIT = int(os.getenv("GROQ_MAX_CHARS_PER_HIT", "800"))

# ChromaDB (Docker: CHROMA_HOST=localhost CHROMA_PORT=8001)
CHROMA_HOST = os.getenv("CHROMA_HOST")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8001"))
CHROMA_PERSIST_PATH = str(_resolve_project_path(os.getenv("CHROMA_PERSIST_PATH", str(DATA_DIR / "chroma"))))
USE_CHROMADB = os.getenv("USE_CHROMADB", "true").lower() in ("1", "true", "yes")
PROFESSOR_DEV_IDS = [
    u.strip().lower()
    for u in os.getenv("PROFESSOR_DEV_IDS", "joao.tavares").split(",")
    if u.strip()
]

# Admin master (acesso total à plataforma). Desabilitado por padrão; reativar com ENABLE_MASTER_ADMIN=true
ENABLE_MASTER_ADMIN = os.getenv("ENABLE_MASTER_ADMIN", "false").lower() in ("1", "true", "yes")
MASTER_ADMIN_IDS = [
    u.strip().lower()
    for u in os.getenv("MASTER_ADMIN_IDS", "joao.tavares").split(",")
    if u.strip()
]

# Admin
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS") or os.getenv("ADMIN_PASSWORD", "")
# Usuários que podem fazer upload de materiais (sem precisar de credenciais admin)
# Ex: ADMIN_UPLOADERS=joao.tavares,maria.silva
ADMIN_UPLOADERS = [
    u.strip().lower()
    for u in os.getenv("ADMIN_UPLOADERS", "joao.tavares").split(",")
    if u.strip()
]

# Segurança
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production-use-long-random-string")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "8"))

if APP_ENV in ("prod", "production"):
    if SECRET_KEY == "change-me-in-production-use-long-random-string":
        raise RuntimeError("SECRET_KEY padrao em producao nao e permitido.")
    if not ADMIN_PASS:
        raise RuntimeError("ADMIN_PASS/ADMIN_PASSWORD vazio em producao nao e permitido.")
else:
    if SECRET_KEY == "change-me-in-production-use-long-random-string":
        logger.warning("SECRET_KEY padrao em uso (modo desenvolvimento).")

# CORS - lista de origens permitidas (não usar * em produção)
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:8080,http://localhost:5173").split(",")
    if origin.strip()
]
if not ALLOWED_ORIGINS:
    ALLOWED_ORIGINS = ["http://localhost:8080"]

# Token limits
TOKEN_LIMITS_FILE = _resolve_project_path(os.getenv("TOKEN_LIMITS_FILE", "token_limits.json"))

# SIGAA
SHARED_DIR_NAME = "shared"
