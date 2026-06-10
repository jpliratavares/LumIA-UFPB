import json

import pytest
from fastapi import HTTPException

from app.services.sigaa_login_service import _parse_sigaa_login_stdout
from app.services.subject_service import get_user_portal_type, get_user_role, save_user_profile


def test_parse_sigaa_login_stdout_reads_role_and_portal():
    stdout = "\n".join(
        [
            "USER_NAME:Isak Silva",
            "USER_PORTAL_TYPE:student",
            "USER_ROLE:student",
            "COURSES:CALCULO I,ALGEBRA LINEAR",
        ]
    )
    parsed = _parse_sigaa_login_stdout(stdout)
    assert parsed["user_name"] == "Isak Silva"
    assert parsed["role"] == "student"
    assert parsed["portal_type"] == "student"
    assert parsed["courses"] == ["CALCULO I", "ALGEBRA LINEAR"]


def test_save_user_profile_keeps_portal_type_distinct_from_role(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("isak", "student", "Isak", portal_type="student")

    profile = json.loads((tmp_path / "isak" / "_profile.json").read_text(encoding="utf-8"))
    assert profile["role"] == "student"
    assert profile["portal_type"] == "student"
    assert get_user_role("isak") == "student"
    assert get_user_portal_type("isak") == "student"


def test_save_user_profile_teacher_portal(monkeypatch, tmp_path):
    monkeypatch.setattr("app.services.subject_service.DATA_DIR", tmp_path)
    save_user_profile("docente1", "teacher", "Docente", portal_type="teacher")

    profile = json.loads((tmp_path / "docente1" / "_profile.json").read_text(encoding="utf-8"))
    assert profile["role"] == "teacher"
    assert profile["portal_type"] == "teacher"


def test_parse_without_user_role_returns_none():
    parsed = _parse_sigaa_login_stdout("USER_NAME:Teste\nCOURSES:A\n")
    assert parsed["role"] is None
