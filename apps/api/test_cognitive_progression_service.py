import pytest

from app.services.cognitive_progression_service import (
    analyze_cognitive_progression,
    build_dok_distribution,
)


def interaction(level):
    return {"dok_level": level, "dok_confidence": 0.8}


def test_build_dok_distribution_counts_and_percentages():
    distribution = build_dok_distribution([
        interaction(1),
        interaction(2),
        interaction(2),
        interaction(3),
    ])

    assert distribution["total"] == 4
    assert distribution["counts"] == {"1": 1, "2": 2, "3": 1, "4": 0}
    assert distribution["percentages"]["2"] == 50.0


def test_analyzer_reports_dominant_level_and_recent_upward_trend():
    result = analyze_cognitive_progression([
        interaction(1),
        interaction(1),
        interaction(2),
        interaction(3),
        interaction(3),
    ])

    assert result["analysis_version"] == "cognitive_progression_v1"
    assert result["dominant_level"] == 3
    assert result["trend"] == "upward"
    assert result["sample_size"] == 5
    assert result["observations"]


def test_analyzer_is_deterministic_for_same_input_rows():
    interactions = [
        interaction(1),
        interaction(2),
        interaction(3),
        interaction(4),
    ]

    assert analyze_cognitive_progression(interactions) == analyze_cognitive_progression(interactions)


@pytest.mark.parametrize("level", [0, 5, "2.9", True, False])
def test_invalid_dok_levels_are_rejected(level):
    with pytest.raises(ValueError):
        build_dok_distribution([interaction(level)])

    with pytest.raises(ValueError):
        analyze_cognitive_progression([interaction(level)])


def test_empty_input_returns_empty_distribution_and_insufficient_data():
    distribution = build_dok_distribution([])
    result = analyze_cognitive_progression([])

    assert distribution == {
        "total": 0,
        "counts": {"1": 0, "2": 0, "3": 0, "4": 0},
        "percentages": {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0},
    }
    assert result["dominant_level"] is None
    assert result["trend"] == "insufficient_data"


def test_two_interactions_have_insufficient_data_for_trend():
    result = analyze_cognitive_progression([interaction(1), interaction(4)])

    assert result["trend"] == "insufficient_data"


def test_analyzer_reports_downward_trend():
    result = analyze_cognitive_progression([
        interaction(4),
        interaction(4),
        interaction(3),
        interaction(1),
        interaction(1),
    ])

    assert result["trend"] == "downward"


def test_analyzer_reports_stable_trend():
    result = analyze_cognitive_progression([
        interaction(4),
        interaction(4),
        interaction(4),
        interaction(2),
        interaction(3),
        interaction(2),
        interaction(3),
        interaction(2),
    ])

    assert result["trend"] == "stable"


def test_trend_uses_last_five_interactions_only():
    result = analyze_cognitive_progression([
        interaction(4),
        interaction(4),
        interaction(4),
        interaction(4),
        interaction(4),
        interaction(1),
        interaction(1),
        interaction(2),
        interaction(3),
        interaction(4),
    ])

    assert result["trend"] == "upward"
    assert "analyzed_at" in result
    assert any("interacoes recentes" in observation.lower() for observation in result["observations"])
