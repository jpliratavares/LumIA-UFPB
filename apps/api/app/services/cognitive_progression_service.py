"""Deterministic cognitive progression summaries for stored DOK interactions."""


_DOK_LEVELS = (1, 2, 3, 4)
_ANALYSIS_VERSION = "cognitive_progression_v1"


def _levels(interactions: list[dict]) -> list[int]:
    levels = []
    for interaction in interactions:
        level = interaction["dok_level"]
        if type(level) is not int or level not in _DOK_LEVELS:
            raise ValueError("dok_level must be a non-boolean integer from 1 to 4")
        levels.append(level)
    return levels


def build_dok_distribution(interactions: list[dict]) -> dict:
    """Return counts and percentages for DOK levels one through four."""
    levels = _levels(interactions)
    counts = {str(level): levels.count(level) for level in _DOK_LEVELS}
    total = len(levels)
    percentages = {
        str(level): round(counts[str(level)] * 100.0 / total, 2) if total else 0.0
        for level in _DOK_LEVELS
    }
    return {"total": total, "counts": counts, "percentages": percentages}


def _trend(levels: list[int]) -> str:
    recent_levels = levels[-5:]
    if len(recent_levels) < 3:
        return "insufficient_data"

    midpoint = len(recent_levels) // 2
    first_half = recent_levels[:midpoint]
    last_half = recent_levels[midpoint:]
    difference = sum(last_half) / len(last_half) - sum(first_half) / len(first_half)
    if difference >= 0.5:
        return "upward"
    if difference <= -0.5:
        return "downward"
    return "stable"


def _observations(trend: str, dominant_level: int | None) -> list[str]:
    observations = []
    if dominant_level is not None:
        observations.append(f"DOK {dominant_level} e o nivel mais frequente no historico analisado.")
    if trend == "upward":
        observations.append("As interacoes recentes indicam aumento na complexidade DOK.")
    elif trend == "downward":
        observations.append("As interacoes recentes indicam reducao na complexidade DOK.")
    elif trend == "stable":
        observations.append("As interacoes recentes indicam estabilidade na complexidade DOK.")
    else:
        observations.append("Mais interacoes sao necessarias para identificar uma tendencia DOK.")
    return observations


def _analyzed_at(interactions: list[dict]) -> float:
    timestamps = [
        float(interaction["timestamp"])
        for interaction in interactions
        if interaction.get("timestamp") is not None
    ]
    return max(timestamps) if timestamps else 0.0


def analyze_cognitive_progression(interactions: list[dict]) -> dict:
    """Summarize DOK distribution, dominant level, and recent progression."""
    levels = _levels(interactions)
    distribution = build_dok_distribution(interactions)
    dominant_level = max(_DOK_LEVELS, key=lambda level: (distribution["counts"][str(level)], level)) if levels else None
    trend = _trend(levels)

    return {
        "analysis_version": _ANALYSIS_VERSION,
        "analyzed_at": _analyzed_at(interactions),
        "sample_size": len(levels),
        "dominant_level": dominant_level,
        "trend": trend,
        "distribution": distribution,
        "observations": _observations(trend, dominant_level),
    }
