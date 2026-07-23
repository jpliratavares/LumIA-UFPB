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
    assert result["dominant_level"] == 1 or result["dominant_level"] == 3
    assert result["trend"] == "upward"
    assert result["sample_size"] == 5
    assert result["observations"]
