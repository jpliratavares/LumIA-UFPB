from app.services.subject_resolver import (
    canonical_subject_key,
    dedupe_subjects,
    resolve_subject,
    same_subject,
)


def test_canonical_subject_key_removes_sigaa_code_and_class_suffix():
    assert (
        canonical_subject_key("8103169_-_MODELAGEM_DE_DADOS_-_T02")
        == "MODELAGEM_DE_DADOS"
    )


def test_canonical_subject_key_normalizes_accents_spaces_and_case():
    assert canonical_subject_key(" MatemÃ¡tica Discreta ") == "MATEMATICA_DISCRETA"
    assert canonical_subject_key("ANALISE E PROJETOS DE SISTEMAS") == "ANALISE_E_PROJETOS_DE_SISTEMAS"


def test_resolve_subject_preserves_raw_and_extracts_sigaa_metadata():
    resolved = resolve_subject("8103169_-_MODELAGEM_DE_DADOS_-_T02")

    assert resolved.raw_subject == "8103169_-_MODELAGEM_DE_DADOS_-_T02"
    assert resolved.subject_key == "MODELAGEM_DE_DADOS"
    assert resolved.display_name == "Modelagem De Dados"
    assert resolved.sigaa_code == "8103169"
    assert resolved.class_section == "T02"


def test_same_subject_requires_same_canonical_key_without_substring_matching():
    assert same_subject("8103169_-_MODELAGEM_DE_DADOS_-_T02", "MODELAGEM_DE_DADOS")
    assert not same_subject(
        "8103169_-_MODELAGEM_DE_DADOS_-_T01",
        "8103169_-_MODELAGEM_DE_DADOS_-_T02",
    )
    assert not same_subject("MODELAGEM_DE_DADOS", "DADOS")
    assert not same_subject("BANCO_DE_DADOS", "MODELAGEM_DE_DADOS")


def test_dedupe_subjects_preserves_distinct_sigaa_class_references():
    subjects = dedupe_subjects([
        "8103169_-_MODELAGEM_DE_DADOS_-_T01",
        "8103169_-_MODELAGEM_DE_DADOS_-_T02",
        "MODELAGEM_DE_DADOS",
        "CALCULO I",
    ])

    assert [subject.subject_key for subject in subjects] == [
        "MODELAGEM_DE_DADOS",
        "MODELAGEM_DE_DADOS",
        "MODELAGEM_DE_DADOS",
        "CALCULO_I",
    ]
    assert [subject.class_section for subject in subjects[:2]] == ["T01", "T02"]
