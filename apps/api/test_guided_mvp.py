import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.security import create_token
from app.services import guided_service, rag_service, professor_service, learning_store
from app.services.subject_resolver import resolve_subject

T1 = "8103169_-_MODELAGEM_DE_DADOS_-_T01"
T2 = "8103169_-_MODELAGEM_DE_DADOS_-_T02"
REF = resolve_subject(T1).subject_ref
OTHER = resolve_subject(T2).subject_ref

def auth(uid):
    return {"Authorization": "Bearer " + create_token(uid)}

@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(guided_service, "DB_PATH", tmp_path / "guided.sqlite3")
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    monkeypatch.setattr(rag_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr("app.routes.admin.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.services.materials_service.DATA_DIR", tmp_path)
    for uid, lesson in [("student1", T1), ("student2", T2), ("teacher1", T1), ("teacher2", T2)]:
        (tmp_path / uid / lesson).mkdir(parents=True)
        (tmp_path / uid / "_enrolled.json").write_text(json.dumps({"subjects": [lesson]}))
    monkeypatch.setattr(professor_service, "get_professor_subjects", lambda uid: {"teacher1": [T1], "teacher2": [T2]}.get(uid, []))
    monkeypatch.setattr("app.routes.admin.get_professor_subjects", professor_service.get_professor_subjects)
    monkeypatch.setattr("app.routes.admin.invalidate_shared", lambda *args: None)
    monkeypatch.setattr("app.routes.admin.trigger_index_subject", lambda *args: None)
    return TestClient(app)

def publish(client, follow_up="Explique com suas próprias palavras."):
    result = client.post("/guided/catalog/" + REF, headers=auth("teacher1"), json={"question": "O que é uma entidade?", "material": "Aula 1, página 3", "follow_up": follow_up})
    assert result.status_code == 200, result.text
    return result.json()["id"]

def test_guided_full_flow_and_privacy(setup, monkeypatch):
    client = setup
    qid = publish(client)
    assert client.get("/guided/catalog/" + REF, headers=auth("teacher2")).status_code == 403
    assert client.post("/guided/offer/" + T1, headers=auth("student2")).status_code == 403
    assert client.post("/guided/offer/" + T1, headers={"X-User-Id": "student1"}).status_code == 401
    other = client.post("/guided/offer/" + T2, headers=auth("student2")).json()
    assert other["questions"] == []
    offer = client.post("/guided/offer/" + T1, headers=auth("student1")).json()
    assert offer["questions"][0]["id"] == qid
    key = offer["attempt_id"]
    path = "/guided/attempt/" + key
    assert client.post(path + "/event", headers=auth("student2"), json={"event": "fallback"}).status_code == 404
    assert client.post(path + "/event", headers=auth("student1"), json={"event": "assessment_completed", "response": "not yet"}).status_code == 409
    async def process(command):
        assert command.guided_question is True
        assert command.message == offer["questions"][0]["question"]
        return {"answer": "Resposta baseada no material.", "model": "test"}
    monkeypatch.setattr("app.routes.guided.process_chat_message", process)
    selected = client.post(path + "/select", headers=auth("student1"), json={"question_id": qid})
    assert selected.status_code == 200, selected.text
    assert selected.json()["follow_up"]
    assert client.post(path + "/select", headers=auth("student1"), json={"question_id": qid}).status_code == 409
    for payload in [{"event": "unresolved"}, {"event": "fallback"}, {"event": "assessment_completed", "response": "PRIVATE response"}]:
        assert client.post(path + "/event", headers=auth("student1"), json=payload).status_code == 200
        assert client.post(path + "/event", headers=auth("student1"), json=payload).status_code == 200
    assert client.post(path + "/event", headers=auth("student1"), json={"event": "assessment_skipped"}).status_code == 409
    report = client.get("/analytics/subjects/" + REF, headers=auth("teacher1"))
    assert report.status_code == 200, report.text
    data = report.json()["engagement"]
    assert data["offered"] == data["selected"] == data["answered"] == data["unresolved"] == data["fallback"] == data["assessment_completed"] == 1
    assert data["selection_rate"] == 1 and data["assessment_completion_rate"] == 1
    assert data["assessment_no_response"] == 0
    resume = client.get("/guided/chat/" + selected.json()["chat_id"], headers=auth("student1")).json()["guidance"]
    assert resume["feedback"] == "unresolved" and resume["assessment"] == "completed" and resume["open_mode"]
    assert client.get("/guided/chat/" + selected.json()["chat_id"], headers=auth("student2")).json()["guidance"] is None
    assert "PRIVATE" not in report.text and "student1" not in report.text
    assert client.get("/analytics/subjects/" + REF, headers=auth("teacher2")).status_code == 403

def test_fallback_and_missing_evidence(setup, monkeypatch):
    client = setup
    qid = publish(client)
    async def process(command):
        return {"answer": "Test", "model": "test"}
    monkeypatch.setattr("app.routes.guided.process_chat_message", process)
    for event in ("assessment_skipped", None):
        key = client.post("/guided/offer/" + T1, headers=auth("student1")).json()["attempt_id"]
        assert client.post("/guided/attempt/" + key + "/select", headers=auth("student1"), json={"question_id": qid}).status_code == 200
        if event:
            assert client.post("/guided/attempt/" + key + "/event", headers=auth("student1"), json={"event": event}).status_code == 200
    key = client.post("/guided/offer/" + T1, headers=auth("student1")).json()["attempt_id"]
    assert client.post("/guided/attempt/" + key + "/event", headers=auth("student1"), json={"event": "fallback"}).status_code == 200
    assert client.post("/guided/attempt/" + key + "/select", headers=auth("student1"), json={"question_id": qid}).status_code == 409
    result = guided_service.aggregate(REF, 30)
    assert result["offered"] == 3 and result["selected"] == 2
    assert result["assessment_skipped"] == 1 and result["assessment_no_response"] == 1
    assert result["assessment_insufficient_evidence"] == 2
    assert result["participants"] == result["returning_participants"] == 1 and result["assessment_completed"] == 0
    assert client.delete("/guided/catalog/" + REF + "/" + qid, headers=auth("teacher2")).status_code == 403
    assert client.delete("/guided/catalog/" + REF + "/" + qid, headers=auth("teacher1")).status_code == 200
    assert client.post("/guided/offer/" + T1, headers=auth("student1")).json()["questions"] == []

def test_material_scope_and_upload(setup):
    client = setup
    headers = auth("teacher1")
    assert client.get("/admin/subjects", headers={"X-User-Id": "teacher1"}).status_code == 403
    assert client.get("/admin/subjects", headers=auth("student1")).status_code == 403
    assert client.get("/admin/subjects", headers=headers).json()["subjects"] == [T1]
    assert client.get("/admin/subjects/" + T2 + "/files", headers=headers).status_code == 403
    for lesson, status in [(T2, 403), ("INVENTED", 403), (T1, 200)]:
        response = client.post("/admin/upload-file", headers=headers, data={"course_name": lesson, "course_id": "local"}, files={"file": ("lecture.txt", b"material", "text/plain")})
        assert response.status_code == status, response.text
    assert client.get("/admin/subjects/" + T1 + "/files", headers=headers).json()["files"][0]["nome"] == "lecture.txt"

def test_model_failure_retry_does_not_double_count_selection(setup, monkeypatch):
    client = setup
    qid = publish(client)
    key = client.post("/guided/offer/" + T1, headers=auth("student1")).json()["attempt_id"]
    path = "/guided/attempt/" + key + "/select"
    async def failing(command):
        return {"answer": "erro", "model": "GROQ_ERROR"}
    monkeypatch.setattr("app.routes.guided.process_chat_message", failing)
    assert client.post(path, headers=auth("student1"), json={"question_id": qid}).status_code == 502
    counts = guided_service.aggregate(REF, 30)
    assert counts["selected"] == 1 and counts["answered"] == 0 and counts["assessment_offered"] == 0
    async def success(command):
        return {"answer": "ok", "model": "test"}
    monkeypatch.setattr("app.routes.guided.process_chat_message", success)
    assert client.post(path, headers=auth("student1"), json={"question_id": qid}).status_code == 200
    counts = guided_service.aggregate(REF, 30)
    assert counts["selected"] == counts["answered"] == 1
