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
