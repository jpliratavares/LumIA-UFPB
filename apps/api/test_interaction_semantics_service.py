from app.services.interaction_semantics_service import classify_interaction_semantics


def test_academic_definition_is_learning_eligible():
    result = classify_interaction_semantics("O que e derivada?", subject="CALCULO_I")

    assert result.kind == "academic"
    assert result.learning_eligible is True
    assert result.confidence >= 0.7


def test_greeting_is_operational_and_not_learning_eligible():
    result = classify_interaction_semantics("Oi, tudo bem?", subject="CALCULO_I")

    assert result.kind == "operational"
    assert result.learning_eligible is False


def test_material_access_request_is_operational_even_if_subject_named():
    result = classify_interaction_semantics(
        "Nao consigo acessar o material de CALCULO_I", subject="CALCULO_I"
    )

    assert result.kind == "operational"
    assert result.learning_eligible is False


def test_ambiguous_message_defaults_to_operational():
    result = classify_interaction_semantics("Pode me ajudar?", subject="CALCULO_I")

    assert result.kind == "operational"
    assert result.learning_eligible is False
    assert result.confidence <= 0.5


def test_academic_notation_does_not_match_operational_grade_marker():
    result = classify_interaction_semantics("Explique a notação de limite.", subject="CALCULO_I")

    assert result.kind == "academic"
    assert result.learning_eligible is True


def test_operational_marker_wins_over_academic_marker():
    result = classify_interaction_semantics(
        "Explique como acessar o material da disciplina.", subject="CALCULO_I"
    )

    assert result.kind == "operational"
    assert result.learning_eligible is False
