from app.services import learning_store
from app.services.learning_recording_service import record_learning_interaction


def test_operational_interaction_is_persisted_but_does_not_rebuild_profile(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    result = record_learning_interaction(
        profile_id=student["profile_id"],
        user_id="alice",
        chat_id="chat-1",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.6,
        dok_source="heuristic",
        dok_methodology_version="webb_dok_cognitive_load_v1",
        dok_prompt_version=None,
        dok_classifier_model=None,
        dok_rationale="recall",
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
        theme=None,
        subject="CALCULO_I",
        answer_model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    assert result.interaction_status == "success"
    assert result.profile_status == "skipped"
    assert learning_store.get_student_learning_profile_by_profile_id(student["profile_id"]) is None


def test_learning_recording_reports_profile_error_when_rebuild_fails(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    def fail_rebuild(*args, **kwargs):
        raise RuntimeError("profile rebuild failed")

    monkeypatch.setattr(
        learning_store,
        "rebuild_learning_profile_by_profile_id",
        fail_rebuild,
    )

    result = record_learning_interaction(
        profile_id=student["profile_id"],
        user_id="alice",
        chat_id="chat-1",
        question="O que e derivada?",
        answer="Resposta",
        dok_level=1,
        dok_confidence=0.6,
        dok_source="heuristic",
        dok_methodology_version="webb_dok_cognitive_load_v1",
        dok_prompt_version=None,
        dok_classifier_model=None,
        dok_rationale="recall",
        interaction_type="academic",
        interaction_type_confidence=0.9,
        interaction_type_reason="content question",
        learning_eligible=True,
        theme="calculo",
        subject="CALCULO_I",
        answer_model="test-model",
        lumia_version="test-version",
        trace_id="trace-1",
    )

    assert result.interaction_id is not None
    assert result.interaction_status == "success"
    assert result.profile_status == "error"
