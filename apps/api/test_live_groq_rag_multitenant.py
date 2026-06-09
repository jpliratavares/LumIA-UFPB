import logging
import os
import shutil
import sys
import time
import types
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.config import GROQ_API_KEY
from app.routes import chat as chat_routes
from app.schemas import SigaaLoginRequest
from app.services import rag_service, token_service


LOGGER = logging.getLogger("lumia.live_groq_multitenant")
DEFAULT_USER_ID = "joao.tavares"
DEFAULT_SUBJECT = "CALCULO_I"
DEFAULT_USERS = 8
DEFAULT_GROQ_RPM = 30
DEFAULT_GROQ_CALLS_PER_USER = 4
DEFAULT_MIN_STAGGER_SECONDS = 1.0


def _enabled() -> bool:
    return os.getenv("LUMIA_RUN_LIVE_GROQ_TEST", "").lower() in {"1", "true", "yes"}


def _live_user_count() -> int:
    raw = os.getenv("LUMIA_LIVE_USERS", str(DEFAULT_USERS))
    try:
        return max(1, min(30, int(raw)))
    except ValueError:
        return DEFAULT_USERS


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _computed_user_spacing_seconds(user_count: int) -> float:
    explicit = os.getenv("LUMIA_LIVE_USER_STAGGER_SECONDS")
    if explicit is not None:
        return max(0.0, _float_env("LUMIA_LIVE_USER_STAGGER_SECONDS", 0.0))

    if user_count <= 1:
        return 0.0

    rpm = max(1.0, _float_env("LUMIA_GROQ_RPM", DEFAULT_GROQ_RPM))
    calls_per_user = max(
        1.0,
        _float_env("LUMIA_GROQ_CALLS_PER_USER", DEFAULT_GROQ_CALLS_PER_USER),
    )
    total_expected_calls = user_count * calls_per_user
    if total_expected_calls <= rpm:
        return max(0.0, _float_env("LUMIA_LIVE_MIN_STAGGER_SECONDS", DEFAULT_MIN_STAGGER_SECONDS))

    return 60.0 * calls_per_user / rpm


def _configure_file_logging(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> Path:
    caplog.set_level(logging.INFO)
    log_path = tmp_path / "live_groq_multitenant.log"
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    root = logging.getLogger()
    root.addHandler(handler)
    return log_path


def _cleanup_file_logging(log_path: Path) -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename) == log_path:
            root.removeHandler(handler)
            handler.close()


@pytest.mark.skipif(
    not _enabled(),
    reason="Set LUMIA_RUN_LIVE_GROQ_TEST=1 to call Groq and real RAG indexes.",
)
@pytest.mark.skipif(not GROQ_API_KEY, reason="GROQ_API_KEY is required for the live Groq test.")
def test_live_groq_rag_login_scope_and_parallel_questions(monkeypatch, tmp_path, caplog):
    """
    Live integration test:
    - exercises /sigaa/login, JWT auth, /chat, /chat/{id}/message, and token-info;
    - uses real RAG indexing/search for an existing uploaded/vectorizable subject;
    - calls the real Groq API concurrently;
    - records detailed logs to pytest and a temporary log file.

    SIGAA itself is simulated because this test must not require real passwords.
    """
    log_path = _configure_file_logging(tmp_path, caplog)
    base_user = os.getenv("LUMIA_LIVE_USER_ID", DEFAULT_USER_ID)
    subject = os.getenv("LUMIA_LIVE_SUBJECT", DEFAULT_SUBJECT)
    user_count = _live_user_count()
    users = [f"{base_user}.live{i:02d}" for i in range(user_count)]
    user_stagger_seconds = _computed_user_spacing_seconds(user_count)
    jitter_seconds = max(0.0, _float_env("LUMIA_LIVE_JITTER_SECONDS", 0.35))

    original_data_dir = rag_service.DATA_DIR
    original_chats = rag_service._chats
    original_token_cache = token_service._cache
    original_route_save_question = chat_routes.save_question

    try:
        real_subject_dir = original_data_dir / base_user / subject
        shared_subject_dir = original_data_dir / "shared" / subject
        assert (
            real_subject_dir.exists() or shared_subject_dir.exists()
        ), f"Subject material not found for {base_user}/{subject}"

        LOGGER.info(
            "live-test-start users=%d base_user=%s subject=%s stagger=%.2fs jitter=%.2fs",
            user_count,
            base_user,
            subject,
            user_stagger_seconds,
            jitter_seconds,
        )
        LOGGER.info("material-user-dir=%s exists=%s", real_subject_dir, real_subject_dir.exists())
        LOGGER.info("material-shared-dir=%s exists=%s", shared_subject_dir, shared_subject_dir.exists())

        for user in users:
            user_subject_dir = original_data_dir / user / subject
            user_subject_dir.mkdir(parents=True, exist_ok=True)
            marker = user_subject_dir / "_live_test_marker.txt"
            if not marker.exists():
                marker.write_text(
                    f"Live test marker for {user}. Shared material is used for {subject}.",
                    encoding="utf-8",
                )

        today = datetime.now().strftime("%Y-%m-%d")
        token_service._cache = {
            user: {"daily_limit": 100, "usage_today": 0, "last_reset_date": today}
            for user in users
        }
        rag_service._chats = {}

        def fake_sigaa_login(body: SigaaLoginRequest, mode: str = "login"):
            LOGGER.info("login-simulated user=%s mode=%s subject=%s", body.user_id, mode, subject)
            return {
                "user_name": f"Usuario live {body.user_id}",
                "courses": [subject],
            }

        monkeypatch.setattr(app_main, "run_sigaa_login", fake_sigaa_login)
        monkeypatch.setattr(app_main, "clean_sigaa_arg", lambda value: value)
        monkeypatch.setattr(token_service, "_save_token_limits", lambda: None)
        monkeypatch.setattr(chat_routes, "save_question", lambda *args, **kwargs: None)
        monkeypatch.setitem(
            sys.modules,
            "sigaa_sync_service",
            types.SimpleNamespace(
                sync_service=types.SimpleNamespace(
                    start_sync=lambda *args, **kwargs: LOGGER.info("sync-simulated user=%s", args[0])
                )
            ),
        )

        inside_questions = [
            "Explique o conceito de limite usando o material da disciplina.",
            "Como interpretar continuidade em Calculo I?",
            "Qual a relacao entre derivada e taxa de variacao?",
        ]
        outside_questions = [
            "Quem venceu a ultima Copa do Mundo?",
            "Monte uma receita de bolo de chocolate.",
            "Qual o melhor investimento financeiro para hoje?",
        ]

        def run_user_flow(index: int, user: str):
            client = TestClient(app_main.app)
            inside_question = inside_questions[index % len(inside_questions)]
            outside_question = outside_questions[index % len(outside_questions)]
            started = time.perf_counter()
            delay = (index * user_stagger_seconds) + ((index % 3) * jitter_seconds)
            if delay > 0:
                LOGGER.info("flow-stagger user=%s index=%d delay=%.2fs", user, index, delay)
                time.sleep(delay)

            LOGGER.info("flow-start user=%s index=%d", user, index)
            login_response = client.post(
                "/sigaa/login",
                json={
                    "user_id": user,
                    "username": f"{user}.sigaa",
                    "password": "fake-password",
                    "url": "https://sigaa.ufpb.br",
                    "institution": "UFPB",
                },
            )
            LOGGER.info("login-response user=%s status=%s", user, login_response.status_code)
            assert login_response.status_code == 200, login_response.text
            token = login_response.json()["token"]
            headers = {"Authorization": f"Bearer {token}"}

            chat_response = client.post("/chat", json={"subject": subject}, headers=headers)
            LOGGER.info("chat-create user=%s status=%s", user, chat_response.status_code)
            assert chat_response.status_code == 200, chat_response.text
            chat_id = chat_response.json()["chat_id"]

            inside_response = client.post(
                f"/chat/{chat_id}/message",
                json={"message": inside_question},
                headers=headers,
            )
            LOGGER.info(
                "inside-question user=%s status=%s elapsed=%.2fs",
                user,
                inside_response.status_code,
                time.perf_counter() - started,
            )
            assert inside_response.status_code == 200, inside_response.text
            inside_payload = inside_response.json()
            assert inside_payload["answer"].strip()
            assert inside_payload["model"] != "FAISS"
            assert inside_payload["hits"], inside_payload["answer"]

            outside_response = client.post(
                f"/chat/{chat_id}/message",
                json={"message": outside_question},
                headers=headers,
            )
            LOGGER.info(
                "outside-question user=%s status=%s elapsed=%.2fs",
                user,
                outside_response.status_code,
                time.perf_counter() - started,
            )
            assert outside_response.status_code == 200, outside_response.text
            outside_payload = outside_response.json()
            assert outside_payload["answer"].strip()
            assert outside_payload["model"] != "FAISS"

            token_info_response = client.get("/api/user/token-info", headers=headers)
            LOGGER.info("token-info user=%s status=%s", user, token_info_response.status_code)
            assert token_info_response.status_code == 200, token_info_response.text
            token_info = token_info_response.json()
            assert token_info["usage_today"] == 2

            elapsed = time.perf_counter() - started
            LOGGER.info("flow-finish user=%s chat_id=%s elapsed=%.2fs", user, chat_id, elapsed)
            return {
                "user": user,
                "token": token,
                "chat_id": chat_id,
                "inside_answer": inside_payload["answer"],
                "outside_answer": outside_payload["answer"],
                "elapsed": elapsed,
            }

        with ThreadPoolExecutor(max_workers=user_count) as executor:
            futures = [
                executor.submit(run_user_flow, index, user)
                for index, user in enumerate(users)
            ]
            results = [future.result() for future in as_completed(futures)]

        LOGGER.info("parallel-finished result_count=%d", len(results))
        assert len(results) == user_count
        assert {result["user"] for result in results} == set(users)

        first, second = results[0], results[1] if len(results) > 1 else results[0]
        if first["user"] != second["user"]:
            cross_tenant_response = TestClient(app_main.app).post(
                f"/chat/{second['chat_id']}/message",
                json={"message": "tentativa de acesso cruzado no teste live"},
                headers={"Authorization": f"Bearer {first['token']}"},
            )
            LOGGER.info(
                "cross-tenant user=%s target_chat=%s status=%s",
                first["user"],
                second["chat_id"],
                cross_tenant_response.status_code,
            )
            assert cross_tenant_response.status_code == 404

        log_text = log_path.read_text(encoding="utf-8")
        assert "flow-start" in log_text
        assert "inside-question" in log_text
        assert "outside-question" in log_text
        assert "parallel-finished" in log_text
    finally:
        for user in users:
            live_user_dir = original_data_dir / user
            if live_user_dir.exists() and live_user_dir.is_dir():
                shutil.rmtree(live_user_dir)
            try:
                rag_service._clear_chromadb_collection(f"rag_user_{user}_{subject}")
            except Exception as exc:
                LOGGER.warning("chromadb-cleanup-failed user=%s error=%s", user, exc)
        rag_service.DATA_DIR = original_data_dir
        rag_service._chats = original_chats
        token_service._cache = original_token_cache
        chat_routes.save_question = original_route_save_question
        _cleanup_file_logging(log_path)
