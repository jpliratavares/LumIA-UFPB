from app.services.rbac_service import is_content_uploader, is_master_admin


def test_master_admin_disabled_by_default():
    assert is_master_admin("joao.tavares") is False
    assert is_master_admin("isak") is False
    assert is_master_admin("aluno.teste") is False


def test_master_admin_when_enabled(monkeypatch):
    monkeypatch.setattr("app.services.rbac_service.ENABLE_MASTER_ADMIN", True)
    assert is_master_admin("joao.tavares") is True
    assert is_master_admin("JOAO.TAVARES") is True
    assert is_master_admin("aluno.teste") is False


def test_uploader_without_master_is_not_platform_admin():
    assert is_content_uploader("maria.upload") is False
    assert is_master_admin("maria.upload") is False
