import subprocess
import sys
import types

from fastapi.testclient import TestClient

from app import main as app_main
from app.schemas import SigaaLoginRequest
from app.services import learning_store
from app.services import sigaa_login_service


def test_sigaa_login_creates_student_with_stable_profile_id(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Alice\nUSER_ROLE:student\nCOURSES:CALCULO I\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="alice",
        username="alice.sigaa",
        password="secret",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
    )

    first = sigaa_login_service.run_sigaa_login(body, mode="login")
    second = sigaa_login_service.run_sigaa_login(body, mode="login")
    student = learning_store.get_student("alice")

    assert first["profile_id"] == second["profile_id"]
    assert student["student_id"] == "alice"
    assert student["sigaa_user_id"] == "alice.sigaa"
    assert student["name"] == "Alice"


def test_sigaa_login_rejects_user_id_that_differs_from_authenticated_username(monkeypatch):
    calls = []
    monkeypatch.setattr(
        app_main,
        "run_sigaa_login",
        lambda body, mode: calls.append((body, mode)) or {},
    )

    response = TestClient(app_main.app).post(
        "/sigaa/login",
        json={
            "user_id": "another-user",
            "username": "authenticated-user",
            "password": "secret",
        },
    )

    assert response.status_code == 400
    assert calls == []


def test_dev_teacher_login_does_not_start_background_sigaa_sync(monkeypatch):
    def fail_sync(*args, **kwargs):
        raise AssertionError("dev teacher login should not start SIGAA sync")

    fake_sync_module = types.SimpleNamespace(sync_service=types.SimpleNamespace(start_sync=fail_sync))
    monkeypatch.setitem(sys.modules, "sigaa_sync_service", fake_sync_module)

    def fake_login(body, mode):
        return {
            "user_name": "Professor Teste",
            "courses": ["CALCULO_I"],
            "role": "teacher",
            "profile_id": "profile-professor-teste",
            "dev_login": True,
        }

    monkeypatch.setattr(app_main, "run_sigaa_login", fake_login)
    response = app_main.sigaa_login(
        SigaaLoginRequest(
            user_id="professor.teste",
            username="professor.teste",
            password="teste123",
        )
    )

    assert response.role == "teacher"
    assert response.subjects == ["CALCULO_I"]
