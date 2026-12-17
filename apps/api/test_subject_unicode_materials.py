import json
import ssl
from urllib.parse import quote

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.security import create_token, validate_subject_component, validate_path_component
from app.services import guided_service, learning_store, professor_service, rag_service
from app.services.subject_aliases import SubjectAliases

CORRECT = "CÁLCULO_VETORIAL_E_GEOMETRIA_ANALÍTICA"
LEGACY = "C_LCULO_VETORIAL_E_GEOMETRIA_ANAL_TICA"
T1 = "123_-_" + CORRECT + "_-_T01"
T2 = "123_-_" + CORRECT + "_-_T02"
T1_LEGACY = "123_-_" + LEGACY + "_-_T01"

def auth(uid):
    return {"Authorization": "Bearer " + create_token(uid)}

def ep(subject):
    return quote(subject, safe="")

@pytest.fixture
def fixture(monkeypatch, tmp_path):
    monkeypatch.setattr(guided_service, "DB_PATH", tmp_path / "guided.sqlite3")
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(rag_service, "INDEX_DIR", tmp_path / "_indices")
    monkeypatch.setattr("app.routes.admin.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.materials_service.DATA_DIR", tmp_path)
    monkeypatch.setattr(rag_service, "USE_CHROMADB", False)
    for uid, subjects in [("teacher_utf", [CORRECT, T1]), ("student_utf", [CORRECT]), ("other_utf", [T2])]:
        (tmp_path / uid).mkdir()
        for subject in subjects:
            (tmp_path / uid / subject).mkdir()
        (tmp_path / uid / "_enrolled.json").write_text(json.dumps({"subjects": subjects}, ensure_ascii=False))
    monkeypatch.setattr(professor_service, "get_professor_subjects", lambda uid: [CORRECT, T1] if uid == "teacher_utf" else [])
    monkeypatch.setattr("app.routes.admin.get_professor_subjects", professor_service.get_professor_subjects)
    monkeypatch.setattr("app.routes.admin.trigger_index_subject", lambda *args: None)
    monkeypatch.setattr("app.routes.admin.trigger_index_user_subject", lambda *args: None)
    for name, filename, content in [(CORRECT, "same.txt", "novo"), (LEGACY, "same.txt", "antigo"), (T1_LEGACY, "t1.txt", "turma 1"), (T2, "t2.txt", "turma 2")]:
        folder = tmp_path / "shared" / name
        folder.mkdir(parents=True)
        (folder / filename).write_text(content, encoding="utf-8")
    return TestClient(app), tmp_path

def test_aliases_unique_and_exact_section():
    a = SubjectAliases([CORRECT, LEGACY, T1, T1_LEGACY, T2, "CALCULO_VETORIAL_E_GEOMETRIA_ANALITICA"])
    assert a.preferred(LEGACY) == CORRECT
    assert set(a.representatives()) == {CORRECT, T1, T2}
    assert a.key(T1) != a.key(T2) != a.key(CORRECT)
    ambiguous = SubjectAliases(["CÁLCULO", "CÓLCULO", "C_LCULO"])
    assert len(ambiguous.representatives()) == 3
    assert len(SubjectAliases(["AVÓ", "AVÔ", "AVO", "AV"]).representatives()) == 4
    assert SubjectAliases(["INTRODUÇÃO_À_ÁLGEBRA", "INTRODU_O_LGEBRA"]).preferred("INTRODU_O_LGEBRA") == "INTRODUÇÃO_À_ÁLGEBRA"

def test_unicode_validation_and_path_traversal():
    assert validate_subject_component(CORRECT) == CORRECT
    for bad in ["../x", "a/b", "a\\b", ".", "a..b", "a\x00b", "a\u202eb", "_debug"]:
        with pytest.raises(HTTPException):
            validate_subject_component(bad)
    with pytest.raises(HTTPException):
        validate_path_component(CORRECT)  # User/chat IDs keep strict ASCII validation.

def test_catalog_upload_legacy_alias_and_student_preliminary(fixture):
    client, root = fixture
    teacher = auth("teacher_utf")
    response = client.get("/admin/subjects", headers=teacher)
    assert response.status_code == 200
    assert set(response.json()["subjects"]) == {CORRECT, T1}
    for alias in (CORRECT, LEGACY):
        listed = client.get("/admin/subjects/" + ep(alias) + "/files", headers=teacher)
        assert listed.status_code == 200, listed.text
        assert len(listed.json()["files"]) == 2
    for name, code in [(CORRECT, 200), (LEGACY, 200), (T2, 403)]:
        result = client.post("/admin/upload-file", headers=teacher,
            data={"course_name": name, "course_id": "x"}, files={"file": ("new.txt", b"hello", "text/plain")})
        assert result.status_code == code, result.text
    assert (root / "shared" / CORRECT / "new.txt").exists()
    assert (root / "shared" / LEGACY / "same.txt").read_text() == "antigo"
    assert client.get("/subjects/" + ep(CORRECT) + "/files", headers=auth("student_utf")).status_code == 200
    offer = client.post("/guided/offer/" + ep(CORRECT), headers=auth("student_utf"))
    assert offer.status_code == 200, offer.text
    assert offer.json()["questions"] == []
    assert client.post("/guided/offer/" + ep(CORRECT), headers=auth("other_utf")).status_code == 403

def test_url_import_uses_tls_and_accepts_unicode(fixture, monkeypatch):
    client, root = fixture
    actual_client = httpx.AsyncClient
    def mock_client(**kwargs):
        assert kwargs["verify"].verify_mode == ssl.CERT_REQUIRED
        assert kwargs["verify"].check_hostname
        async def respond(request):
            return httpx.Response(200, headers={"Content-Type": "text/plain"}, text="new material")
        return actual_client(transport=httpx.MockTransport(respond), **kwargs)
    monkeypatch.setattr("app.routes.admin.httpx.AsyncClient", mock_client)
    response = client.post("/admin/upload-url", headers=auth("teacher_utf"),
        json={"url":"https://example.org/lecture.txt", "course_name": CORRECT, "course_id": "x"})
    assert response.status_code == 200, response.text
    assert (root / "shared" / CORRECT / "lecture.txt").read_text() == "new material"

def test_rag_reads_both_names_and_never_other_sections(fixture, monkeypatch):
    _, root = fixture
    monkeypatch.setattr(rag_service, "_shared_stores", {})
    monkeypatch.setattr(rag_service, "_user_stores", {})
    monkeypatch.setattr(rag_service, "_store_meta", {})
    class Store:
        def __init__(self, *args, **kwargs):
            self.chunks = []
        def load(self, path):
            return False
        def build(self, docs):
            self.chunks = docs
        def save(self, path):
            pass
    monkeypatch.setattr(rag_service, "VectorStore", Store)
    store, _ = rag_service._get_shared_store(CORRECT)
    assert {doc["text"] for doc in store.chunks} == {"antigo", "novo"}
    assert rag_service._get_shared_store(LEGACY)[0] is store
    store, _ = rag_service.ensure_store("student_utf", CORRECT)
    assert {doc["text"] for doc in store.chunks} == {"antigo", "novo"}
    store, _ = rag_service._get_shared_store(T1)
    assert {doc["text"] for doc in store.chunks} == {"turma 1"}
    assert rag_service._subject_index_key(T1) != rag_service._subject_index_key(T2)
    rag_service.invalidate_shared(LEGACY)
    assert rag_service._subject_index_key(CORRECT) not in rag_service._shared_stores
