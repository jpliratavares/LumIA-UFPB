import json

from app.services import learning_store
from app.services.pipeline_observer import save_pipeline_observation


def test_pipeline_observer_persists_profile_stage_and_classifier_metadata(tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    student = learning_store.upsert_student("alice", "alice.sigaa", "Alice", "student", [])

    metric = save_pipeline_observation(
        trace_id="trace-1",
        profile_id=student["profile_id"],
        interaction_id=None,
        user_id="alice",
        chat_id="chat-1",
        subject="CALCULO_I",
        pipeline_times={"total": 0.1},
        tokens={"total_tokens": 1},
        processing_times={"dok_classification": 0.01},
        request_status="success",
        stage_statuses={"dok_classification": "success"},
        classifier_metadata={"dok_source": "heuristic"},
        analysis_metadata={"profile_rebuild": "skipped"},
        model="test-model",
        lumia_version="test-version",
    )

    assert metric["profile_id"] == student["profile_id"]
    assert json.loads(metric["stage_statuses_json"])["dok_classification"] == "success"
    assert json.loads(metric["classifier_metadata_json"])["dok_source"] == "heuristic"
