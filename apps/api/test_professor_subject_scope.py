import json

from app.services import learning_store, professor_service


def _configure_professor_service(monkeypatch, tmp_path):
    monkeypatch.setattr(professor_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(professor_service, "_PROFESSOR_SUBJECTS_CACHE", {})
    monkeypatch.setattr(professor_service, "_PROFESSOR_JSON_PATH", tmp_path / "professor_subjects.json")
    monkeypatch.setattr(professor_service, "PROFESSOR_DEV_IDS", set())


def test_professor_scope_resolves_enrolled_sigaa_names_to_student_subject_keys(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    learning_store.upsert_student("dorgival.netto", "dorgival.netto", "Dorgival", "teacher", [])
    teacher_dir = tmp_path / "dorgival.netto"
    teacher_dir.mkdir(parents=True)
    (teacher_dir / "_enrolled.json").write_text(
        json.dumps({
            "subjects": [
                "8103169_-_MODELAGEM_DE_DADOS_-_T02",
                "8103151_-_ENGENHARIA_DE_SOFTWARE_-_T01",
            ]
        }),
        encoding="utf-8",
    )
    _configure_professor_service(monkeypatch, tmp_path)

    refs = professor_service.get_professor_subject_refs("dorgival.netto")

    assert [ref["subject_key"] for ref in refs] == [
        "MODELAGEM_DE_DADOS",
        "ENGENHARIA_DE_SOFTWARE",
    ]
    assert refs[0]["raw_subject"] == "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    assert professor_service.is_professor_of("dorgival.netto", "MODELAGEM_DE_DADOS")
    assert not professor_service.is_professor_of("dorgival.netto", "BANCO_DE_DADOS")


def test_professor_scope_uses_json_mapping_with_canonical_comparison(monkeypatch, tmp_path):
    (tmp_path / "professor_subjects.json").write_text(
        json.dumps({"docente.teste": ["8103169_-_MODELAGEM_DE_DADOS_-_T02"]}),
        encoding="utf-8",
    )
    _configure_professor_service(monkeypatch, tmp_path)

    assert professor_service.get_professor_subjects("docente.teste") == [
        "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    ]
    assert professor_service.is_professor_of("docente.teste", "MODELAGEM_DE_DADOS")


def test_student_enrollment_file_does_not_grant_professor_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    learning_store.upsert_student("aluno", "aluno", "Aluno", "student", ["CALCULO_I"])
    student_dir = tmp_path / "aluno"
    student_dir.mkdir()
    (student_dir / "_enrolled.json").write_text(
        json.dumps({"subjects": ["8103169_-_MODELAGEM_DE_DADOS_-_T02"]}),
        encoding="utf-8",
    )
    _configure_professor_service(monkeypatch, tmp_path)

    assert professor_service.get_professor_subjects("aluno") == []
    assert professor_service.get_professor_subject_refs("aluno") == []
    assert not professor_service.is_professor_of("aluno")


def test_persisted_teacher_role_can_use_enrollment_subject_scope(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")
    learning_store.upsert_student("docente", "docente", "Docente", "teacher", [])
    teacher_dir = tmp_path / "docente"
    teacher_dir.mkdir()
    (teacher_dir / "_enrolled.json").write_text(
        json.dumps({"subjects": ["8103169_-_MODELAGEM_DE_DADOS_-_T01", "8103169_-_MODELAGEM_DE_DADOS_-_T02"]}),
        encoding="utf-8",
    )
    _configure_professor_service(monkeypatch, tmp_path)

    refs = professor_service.get_professor_subject_refs("docente")

    assert [ref["class_section"] for ref in refs] == ["T01", "T02"]
    assert professor_service.is_professor_of("docente", "MODELAGEM_DE_DADOS")
