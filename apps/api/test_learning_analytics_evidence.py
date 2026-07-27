from app.services import learning_store


def test_academic_evidence_query_excludes_operational_interactions(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice", "Alice", "student", ["CALCULO_I"])
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="Oi",
        answer="Ola",
        dok_level=1,
        dok_confidence=0.2,
        theme=None,
        subject="CALCULO_I",
        model="test",
        lumia_version="test",
        trace_id="trace-op",
        interaction_type="operational",
        interaction_type_confidence=0.9,
        interaction_type_reason="greeting",
        learning_eligible=False,
    )
    learning_store.save_student_interaction(
        student_id="alice",
        profile_id=student["profile_id"],
        chat_id="chat",
        question="O que e entidade em modelagem de dados?",
        answer="Uma entidade representa...",
        dok_level=1,
        dok_confidence=0.8,
        theme="Entidades",
        subject="MODELAGEM_DE_DADOS",
        model="test",
        lumia_version="test",
        trace_id="trace-ac",
        interaction_type="academic",
        learning_eligible=True,
    )

    rows = learning_store.list_academic_interactions_for_profiles([student["profile_id"]])

    assert len(rows) == 1
    assert rows[0]["trace_id"] == "trace-ac"


def test_interaction_evidence_hash_changes_when_dok_or_interaction_changes():
    base = [{
        "interaction_id": "a",
        "profile_id": "p",
        "subject": "MODELAGEM_DE_DADOS",
        "dok_level": 1,
        "dok_confidence": 0.8,
        "dok_source": "test",
        "timestamp": 1.0,
        "theme": "Entidades",
    }]
    changed = [dict(base[0], dok_level=2)]

    assert learning_store.build_interaction_evidence_hash(base)
    assert learning_store.build_interaction_evidence_hash(base) != learning_store.build_interaction_evidence_hash(changed)
