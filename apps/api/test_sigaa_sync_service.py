import unittest
import subprocess
from apps.api.sigaa_sync_service import normalize_course_name
from apps.api.sigaa_sync_service import SIGAASyncService, SyncStatus
from apps.api.app.schemas import SigaaLoginRequest
from apps.api.app.services import sigaa_login_service

class TestNormalizeCourseName(unittest.TestCase):

    def test_normalize_course_name(self):
        # Test replacing underscores with spaces
        self.assertEqual(normalize_course_name("INTRODUCAO_A_PROGRAMACAO"), "INTRODUCAO A PROGRAMACAO")

        # Test removing accents
        self.assertEqual(normalize_course_name("INTRODUÇÃO_A_PROGRAMACÃO"), "INTRODUCAO A PROGRAMACAO")

        # Test mixed case
        self.assertEqual(normalize_course_name("Calculo_I"), "Calculo I")

        # Test empty string
        self.assertEqual(normalize_course_name(""), "")

if __name__ == "__main__":
    unittest.main()


def test_sigaa_login_passes_password_only_in_environment(monkeypatch):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["env"] = kwargs["env"]
        return subprocess.CompletedProcess(cmd, 0, stdout="USER_NAME:Teste\nUSER_PORTAL_TYPE:student\nUSER_ROLE:student\nCOURSES:A,B\n", stderr="")

    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="20250000000",
        username="sigaa.user",
        password="secret-password",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
    )

    result = sigaa_login_service.run_sigaa_login(body, mode="login")

    assert result == {
        "user_name": "Teste",
        "courses": ["A", "B"],
        "role": "student",
        "portal_type": "student",
    }
    assert captured["env"]["SIGAA_PASSWORD"] == "secret-password"
    assert captured["env"]["SIGAA_USERNAME"] == "sigaa.user"
    assert all("secret-password" not in arg for arg in captured["cmd"])
    assert not any(arg.startswith("--password=") for arg in captured["cmd"])


def test_sigaa_login_parses_teacher_role(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Docente Teste\nUSER_PORTAL_TYPE:teacher\nUSER_ROLE:teacher\nCOURSES:BANCO DE DADOS,COMPILADORES\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="docente.teste",
        username="docente.teste",
        password="secret-password",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
        portal_type="teacher",
    )

    result = sigaa_login_service.run_sigaa_login(body, mode="login")

    assert result == {
        "user_name": "Docente Teste",
        "courses": ["BANCO DE DADOS", "COMPILADORES"],
        "role": "teacher",
        "portal_type": "teacher",
    }


def test_sigaa_login_removes_academic_period_from_courses(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Teste\nUSER_PORTAL_TYPE:student\nUSER_ROLE:student\nCOURSES:BANCO DE DADOS - 2025.1,2025.1 - COMPILADORES,ENGENHARIA (2025.1)\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="20250000000",
        username="sigaa.user",
        password="secret-password",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
    )

    result = sigaa_login_service.run_sigaa_login(body, mode="login")

    assert result["courses"] == ["BANCO DE DADOS", "COMPILADORES", "ENGENHARIA"]


def test_sigaa_login_persists_subject_directories(monkeypatch, tmp_path):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Docente Teste\nUSER_PORTAL_TYPE:teacher\nUSER_ROLE:teacher\nCOURSES:BANCO DE DADOS,COMPILADORES\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="docente.teste",
        username="docente.teste",
        password="secret-password",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
        portal_type="teacher",
    )

    sigaa_login_service.run_sigaa_login(body, mode="login")

    assert (tmp_path / "docente.teste" / "BANCO DE DADOS").is_dir()
    assert (tmp_path / "docente.teste" / "COMPILADORES").is_dir()


def test_sigaa_sync_worker_passes_password_only_in_environment(monkeypatch):
    captured = {}

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["env"] = kwargs["env"]
        raise RuntimeError("stop after capturing subprocess arguments")

    monkeypatch.setattr("subprocess.Popen", fake_popen)

    service = SIGAASyncService()
    service.status["20250000000"] = SyncStatus(status="running", progress=0.0)

    service._sync_worker(
        user_id="20250000000",
        username="sigaa.user",
        password="secret-password",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
        mode="sync",
    )

    assert captured["env"]["SIGAA_PASSWORD"] == "secret-password"
    assert captured["env"]["SIGAA_USERNAME"] == "sigaa.user"
    assert all("secret-password" not in arg for arg in captured["cmd"])
    assert not any(arg.startswith("--password=") for arg in captured["cmd"])
