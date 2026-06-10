from app.services.subject_service import (
    build_subject_record,
    canonical_subject_key,
    extract_discipline_name,
    find_matching_subject,
    subject_keys_match,
)


def test_extract_discipline_name_unifies_teacher_and_student_titles():
    student = "8103151 - MODELAGEM DE DADOS - T01"
    teacher = "8103151 - MODELAGEM DE DADOS - DORGIVAL - T01"
    teacher_com = "DORGIVAL COM MODELAGEM DE DADOS"

    assert extract_discipline_name(student) == "MODELAGEM DE DADOS"
    assert extract_discipline_name(teacher) == "MODELAGEM DE DADOS"
    assert extract_discipline_name(teacher_com) == "MODELAGEM DE DADOS"


def test_canonical_subject_key_matches_variants():
    student = "8103151 - MODELAGEM DE DADOS - T01"
    teacher = "8103151 - MODELAGEM DE DADOS - DORGIVAL - T01"

    assert subject_keys_match(student, teacher)
    assert canonical_subject_key(student) == canonical_subject_key(teacher)


def test_find_matching_subject_by_canonical_key():
    available = ["8103151_MODELAGEM_DE_DADOS"]
    requested = "8103151 - MODELAGEM DE DADOS - DORGIVAL - T01"
    assert find_matching_subject(requested, available) == available[0]


def test_build_subject_record():
    record = build_subject_record("8103151 - MODELAGEM DE DADOS - T01")
    assert record["id"] == "8103151_MODELAGEM_DE_DADOS"
    assert record["name"] == "MODELAGEM DE DADOS"
    assert "MODELAGEM" in record["raw"]
