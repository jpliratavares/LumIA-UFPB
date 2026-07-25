# Review Package Task 4

## Base
d23723c

## Head
b4d1503cc111c783a74743c9bfa74328db4037d3

## Commits
b4d1503 feat: create students on sigaa login

## Stat
 apps/api/app/main.py                         |  3 +++
 apps/api/app/schemas.py                      |  1 +
 apps/api/app/services/sigaa_login_service.py | 17 +++++++++++-
 apps/api/test_sigaa_sync_service.py          |  5 +++-
 apps/api/test_student_login_persistence.py   | 39 ++++++++++++++++++++++++++++
 5 files changed, 63 insertions(+), 2 deletions(-)

## Diff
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
diff --git a/apps/api/app/schemas.py b/apps/api/app/schemas.py
index 1427ed9..f56d976 100644
--- a/apps/api/app/schemas.py
+++ b/apps/api/app/schemas.py
@@ -77,20 +77,21 @@ class UserTokenStats(BaseModel):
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
