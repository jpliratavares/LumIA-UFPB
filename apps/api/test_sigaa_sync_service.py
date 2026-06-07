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
        return subprocess.CompletedProcess(cmd, 0, stdout="USER_NAME:Teste\nCOURSES:A,B\n", stderr="")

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

    assert result == {"user_name": "Teste", "courses": ["A", "B"]}
    assert captured["env"]["SIGAA_PASSWORD"] == "secret-password"
    assert captured["env"]["SIGAA_USERNAME"] == "sigaa.user"
    assert all("secret-password" not in arg for arg in captured["cmd"])
    assert not any(arg.startswith("--password=") for arg in captured["cmd"])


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
