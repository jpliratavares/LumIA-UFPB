"""Read-only Render pilot. Run from apps/api with uvicorn render_pilot:app."""
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI

# Isolate this process from real data and credentials. No login or write routes.
_storage = TemporaryDirectory(prefix="lumia-pilot-")
os.environ.update(
    APP_ENV="production", USE_CHROMADB="false", DATA_DIR=_storage.name,
    LEARNING_DB_PATH=str(Path(_storage.name) / "learning.sqlite3"),
    SECRET_KEY=secrets.token_urlsafe(48), ADMIN_PASSWORD=secrets.token_urlsafe(48),
)

from app.routes.health import health, readiness
from app.services.learning_store import init_learning_store
from app.services import dok_evidence_experiment as dok


@asynccontextmanager
async def lifespan(app):
    init_learning_store()
    yield


app = FastAPI(title="LumIA • Piloto sem dados reais", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
app.get("/health")(health)
app.get("/readyz")(readiness)


@app.get("/")
def index():
    return {"project": "LumIA UFPB", "mode": "read-only", "storage": "ephemeral SQLite",
            "live_inference": False, "example": "/demo/dok", "readiness": "/readyz"}


@app.get("/demo/dok")
def example():
    """Validate the repository's public sample without accepting arbitrary inputs."""
    root = Path(__file__).parent / "benchmarks" / "dok_evidence"
    case = dok.ExperimentCase.model_validate_json((root / "illustrative_case.json").read_bytes())
    extraction = dok.EvidenceExtraction.model_validate_json(
        (root / "illustrative_extraction.json").read_bytes()
    )
    dok.validate_case(case)
    reviews = dok.validate_evidence(case, extraction)
    return {"mode": "saved_extraction", "rubric_version": case.rubric_version,
            "target": case.target, "reviews": reviews, "decision": dok.decide(case, reviews)}
