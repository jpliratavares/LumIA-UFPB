"""
Entry point legado - usa a nova aplicação modular em app.main.
Para rodar: uvicorn server:app --reload --port 8000
Ou: python run.py
"""
from app.main import app

__all__ = ["app"]
