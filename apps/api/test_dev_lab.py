"""RBAC, isolation, and deterministic experimental conversation checks."""
import sqlite3
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import create_token
from app.services import dev_lab_auth as auth, dev_lab_service as lab

PREFIX = "/api/dev-lab"
SECRET = "test-only-local-password"

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("LUMIA_LAB_ENABLED", "1")
    monkeypatch.setenv("LUMIA_LAB_PASSWORD", SECRET)
    monkeypatch.setattr(lab, "DATA_DIR", tmp_path)
    monkeypatch.setattr(lab, "DB_PATH", tmp_path / "_dev_lab" / "sessions.sqlite3")
    return TestClient(app)

def login(client, password=SECRET):
    return client.post("/sigaa/login", json={"user_id": auth.DEV_USER, "username": auth.DEV_USER, "password": password})

def header(token):
    return {"Authorization": "Bearer " + token}

def developer(client):
    response = login(client)
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "developer"
    return header(response.json()["token"])

def start(client, headers):
    response = client.post(PREFIX + "/sessions", headers=headers, json={"subject": lab.DEMO, "mode": "demo"})
    assert response.status_code == 200, response.text
    return response.json()

def test_all_endpoints_deny_normal_users_and_forged_roles(client):
    paths = [("get", "/capabilities"), ("get", "/sessions"), ("post", "/sessions"),
             ("get", "/sessions/test"), *[("post", "/sessions/test/" + p) for p in ("select","free","message","resolution")]]
    attempted = [{}, {"X-User-Id": auth.DEV_USER}, {"X-Admin-User": "admin", "X-Admin-Pass": "test"},
                 *[header(create_token(user)) for user in ["student", "professor", "admin", auth.DEV_USER]]]
    for method, path in paths:
        for headers in attempted:
            assert client.request(method, PREFIX + path, headers=headers).status_code == 403
    assert not lab.DB_PATH.exists()
    assert login(client, "wrong").status_code == 401
    dev = developer(client)
    assert client.get(PREFIX + "/capabilities", headers=dev).status_code == 200
    assert client.get("/analytics/subjects", headers=dev).status_code in (401, 403)
    assert client.get("/admin/subjects", headers=dev).status_code == 403
    assert client.post("/guided/offer/ANY", headers=dev, json={}).status_code == 401

def test_disabled_and_production_reject_even_valid_developer_token(client, monkeypatch):
    dev = developer(client)
    monkeypatch.setenv("LUMIA_LAB_ENABLED", "0")
    assert login(client).status_code == 404
    assert client.get(PREFIX + "/capabilities", headers=dev).status_code == 404
    monkeypatch.setenv("LUMIA_LAB_ENABLED", "1")
    monkeypatch.setenv("APP_ENV", "production")
    assert login(client).status_code == 404
    assert client.get(PREFIX + "/capabilities", headers=dev).status_code == 404

def test_demo_selection_evidence_popup_and_persistence(client):
    dev = developer(client)
    s = start(client, dev)
    key = PREFIX + "/sessions/" + s["id"]
    assert len(s["questions"]) == 2 and s["classification"] == "insufficient_evidence"
    assert client.post(key + "/resolution", headers=dev, json={"value": "resolved"}).status_code == 409
    s = client.post(key + "/select", headers=dev, json={"question_id": s["questions"][0]["id"]}).json()
    assert s["messages"][0]["role"] == "suggested" and s["evidence"] == []
    s = client.post(key + "/message", headers=dev, json={"text": "O produto escalar é sempre zero."}).json()
    assert not s["resolution_open"] and s["evidence"][0]["kind"] == "gap"
    s = client.post(key + "/message", headers=dev, json={"text": "Se os vetores são ortogonais, o cosseno de 90 graus é zero."}).json()
    assert s["resolution_open"] and [i["kind"] for i in s["evidence"]] == ["gap", "reach"]
    assert s["classification"] == "synthetic_fixture"
    s = client.post(key + "/resolution", headers=dev, json={"value":"partial"}).json()
    assert s["resolution"] == "partial" and not s["resolution_open"]
    assert client.get(key, headers=dev).json() == s
    assert client.post(key + "/resolution", headers=dev, json={"value": "resolved"}).status_code == 409
    assert client.get(key, headers=header(create_token("teacher"))).status_code == 403
    assert not (lab.DATA_DIR / "guided.sqlite3").exists()
    with sqlite3.connect(lab.DB_PATH) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1

def test_free_chat_and_unanswered_feedback(client):
    dev = developer(client)
    s = start(client, dev)
    key = PREFIX + "/sessions/" + s["id"]
    s = client.post(key + "/free", headers=dev, json={}).json()
    assert s["selected"] == "free"
    for msg in ("Uma dúvida nova", "Obrigado"):
        s = client.post(key + "/message", headers=dev, json={"text": msg}).json()
    assert s["resolution_open"]
    s = client.post(key + "/message", headers=dev, json={"text": "Quero continuar"}).json()
    assert not s["resolution_open"]
    assert s["classification"] == "insufficient_evidence"
    assert any(e["kind"] == "resolution_dismissed_by_message" for e in s["events"])

def test_live_generation_scoped_and_model_evidence_guard(client, monkeypatch, tmp_path):
    dev = developer(client)
    subject = "CÁLCULO_VETORIAL"
    (tmp_path / "shared" / subject).mkdir(parents=True)
    (tmp_path / "shared" / subject / "aula.txt").write_text("Produto escalar")
    monkeypatch.setattr(lab.llm_service, "GROQ_API_KEY", "test-key")
    async def sources(s, query, mode):
        assert s == subject and mode == "live"
        return [{"source": "aula.txt", "text": "Produto escalar"}]
    monkeypatch.setattr(lab, "_sources", sources)
    async def structured(system, payload, schema):
        if schema is lab.Generation:
            return lab.Generation(questions=[lab.Candidate(question="Explique A", objective="Compreender A", intended_dok=2, source_index=1)])
        return lab.Turn(answer="Considere este conceito.", closure=True,
                        evidence=[lab.Evidence(kind="reach", quote="Eu compreendi A", observation="Explicação experimental"),
                                  lab.Evidence(kind="gap", quote="invented", observation="Não registrar")])
    monkeypatch.setattr(lab, "_structured", structured)
    assert client.post(PREFIX+"/sessions", headers=dev, json={"subject":"OUTRA", "mode":"live"}).status_code == 403
    s = client.post(PREFIX+"/sessions", headers=dev, json={"subject":subject, "mode":"live"}).json()
    assert s["questions"][0]["source"] == "aula.txt" and s["questions"][0]["intended_dok"] == 2
    key = PREFIX + "/sessions/" + s["id"]
    s = client.post(key+"/select", headers=dev,json={"question_id":s["questions"][0]["id"]}).json()
    assert not s["evidence"]
    s = client.post(key+"/message", headers=dev,json={"text":"Eu compreendi A"}).json()
    assert len(s["evidence"]) == 1
    assert s["classification"] == "pending_expert_validation"
    assert s["resolution_open"]

def test_scope_revocation_blocks_stored_live_session(client, monkeypatch, tmp_path):
    dev = developer(client)
    subject = "CALCULO"
    (tmp_path / "shared" / subject).mkdir(parents=True)
    material = tmp_path / "shared" / subject / "a.txt"
    material.write_text("A")
    monkeypatch.setattr(lab.llm_service, "GROQ_API_KEY", "test-key")
    async def sources(*args): return [{"source": "a.txt", "text": "A"}]
    async def generate(*args):
        return lab.Generation(questions=[lab.Candidate(question="O que é A?", objective="Aprender", source_index=1)])
    monkeypatch.setattr(lab, "_sources", sources)
    monkeypatch.setattr(lab, "_structured", generate)
    s = client.post(PREFIX+"/sessions", headers=dev, json={"subject":subject, "mode":"live"}).json()
    material.unlink()
    assert client.get(PREFIX+"/sessions/"+s["id"], headers=dev).status_code == 403
    assert client.get(PREFIX+"/sessions", headers=dev).json() == []


def test_dynamic_shared_corpus_is_scoped_and_calls_model_only_in_live_mode(client, monkeypatch, tmp_path):
    dev = developer(client)
    subject = "CÁLCULO_VETORIAL_E_GEOMETRIA_ANALÍTICA"
    (tmp_path / "shared" / subject).mkdir(parents=True)
    material = tmp_path / "shared" / subject / "vetores.pdf"
    material.write_bytes(b"test PDF fixture")
    (tmp_path / "shared" / "OUTRA_DISCIPLINA").mkdir()
    (tmp_path / "shared" / "OUTRA_DISCIPLINA" / "_materia_encontrada.txt").write_text("metadata")
    (tmp_path / "shared" / subject / "_debug_course_failed.html").write_text("debug")
    (tmp_path / "private_student" / "CALCULO_VETORIAL").mkdir(parents=True)
    (tmp_path / "private_student" / "CALCULO_VETORIAL" / "private.txt").write_text("private")
    monkeypatch.setattr(lab.llm_service, "GROQ_API_KEY", None)
    cap = client.get(PREFIX + "/capabilities", headers=dev).json()
    assert cap["live_subjects"] == [subject]
    assert not cap["live_available"]
    assert client.post(PREFIX + "/sessions", headers=dev, json={"subject": subject, "mode": "live"}).status_code == 503
    monkeypatch.setattr(lab.llm_service, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(lab.llm_service, "_get_groq_client", lambda: object())
    calls = []
    class Store:
        def search(self, query, *, top_k, min_score, source_filter):
            assert source_filter == {f"{subject}/vetores.pdf"}
            # Emulate a stale store returning an internal source despite the filter.
            return [{"source": f"{subject}/vetores.pdf", "text": "O produto escalar relaciona vetores."},
                    {"source": f"{subject}/_debug_course_failed.html", "text": "debug leak"}]
    monkeypatch.setattr(lab.rag_service, "_get_shared_store", lambda s: (Store(), {}))
    async def groq(client, messages, **kwargs):
        payload = json.loads(messages[-1]["content"])
        calls.append(payload)
        if len(calls) == 1:
            return json.dumps({"questions": [{"question": "O que é produto escalar?", "objective": "Compreender vetores", "source_index": 1}]})
        return json.dumps({"answer": "Explique sua interpretação.", "closure": False, "evidence": []})
    monkeypatch.setattr(lab.llm_service, "_call_groq", groq)
    demo = start(client, dev)
    demo_key = PREFIX + "/sessions/" + demo["id"]
    assert client.post(demo_key + "/free", headers=dev, json={}).status_code == 200
    assert client.post(demo_key + "/message", headers=dev, json={"text": "Teste"}).status_code == 200
    assert calls == []
    assert client.post(PREFIX + "/sessions", headers=dev, json={"subject": "OUTRA_DISCIPLINA", "mode": "live"}).status_code == 403
    response = client.post(PREFIX + "/sessions", headers=dev, json={"subject": subject, "mode": "live"})
    assert response.status_code == 200, response.text
    s = response.json()
    assert s["model"] == lab.GROQ_MODEL
    assert len(calls) == 1 and calls[0]["sources"][0]["source"] == "vetores.pdf"
    assert len(calls[0]["sources"]) == 1
    key = PREFIX + "/sessions/" + s["id"]
    assert client.post(key + "/select", headers=dev, json={"question_id": s["questions"][0]["id"]}).status_code == 200
    assert client.post(key + "/message", headers=dev, json={"text": "Minha interpretação"}).status_code == 200
    assert len(calls) == 3 and calls[-1]["student_message"] == "Minha interpretação"
    # New uploads become discoverable without changing server configuration.
    uploaded = tmp_path / "shared" / "ARQUITETURA_DE_COMPUTADORES"
    uploaded.mkdir()
    (uploaded / "Barramento_de_um_computador.pdf").write_bytes(b"test")
    assert set(client.get(PREFIX + "/capabilities", headers=dev).json()["live_subjects"]) == {subject, uploaded.name}
    material.unlink()
    assert client.get(PREFIX + "/capabilities", headers=dev).json()["live_subjects"] == [uploaded.name]
    assert client.get(key, headers=dev).status_code == 403


def test_objective_abstention_has_popup_error_contract(client, monkeypatch, tmp_path):
    dev = developer(client)
    subject = "CALCULO_VETORIAL"
    folder = tmp_path / "shared" / subject
    folder.mkdir(parents=True)
    (folder / "material.txt").write_text("Conceitos gerais de vetores.")
    monkeypatch.setattr(lab.llm_service, "GROQ_API_KEY", "test-key")
    async def sources(*args, **kwargs):
        assert kwargs == {"objective_search": True, "search_terms": []}
        return [{"source": "material.txt", "text": "Conceitos gerais de vetores."}]
    async def abstain(*args):
        if args[-1] is lab.ObjectiveSearchPlan:
            return lab.ObjectiveSearchPlan(terms=[])
        return lab.Generation(questions=[])
    monkeypatch.setattr(lab, "_sources", sources)
    monkeypatch.setattr(lab, "_structured", abstain)
    response = client.post(PREFIX + "/sessions", headers=dev, json={
        "subject": subject, "objective": "Entender produto vetorial", "mode": "live",
    })
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "objective_unsupported"
    assert "referências suficientes" in response.json()["detail"]["message"]
    assert not lab.DB_PATH.exists()
