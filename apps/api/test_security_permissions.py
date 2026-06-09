import pytest
from fastapi import HTTPException

from apps.api.app import security


def test_admin_or_uploader_allows_professor(monkeypatch):
    monkeypatch.setattr(security, "decode_token", lambda token: "docente.teste")

    def fake_is_professor_of(user_id, subject=None):
      return user_id == "docente.teste"

    monkeypatch.setattr(
        "apps.api.app.services.professor_service.is_professor_of",
        fake_is_professor_of,
    )

    assert security.require_admin_or_uploader(authorization="Bearer token") is True


def test_admin_or_uploader_rejects_regular_student(monkeypatch):
    monkeypatch.setattr(security, "decode_token", lambda token: "aluno.teste")
    monkeypatch.setattr(
        "apps.api.app.services.professor_service.is_professor_of",
        lambda user_id, subject=None: False,
    )

    with pytest.raises(HTTPException) as exc:
        security.require_admin_or_uploader(authorization="Bearer token")

    assert exc.value.status_code == 403
