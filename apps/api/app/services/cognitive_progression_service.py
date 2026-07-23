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
    if len(levels) < 3:
        return "insufficient_data"

    midpoint = len(levels) // 2
    first_half = levels[:midpoint]
    last_half = levels[midpoint:]
    difference = sum(last_half) / len(last_half) - sum(first_half) / len(first_half)
    if difference >= 0.5:
        return "upward"
    if difference <= -0.5:
        return "downward"
    return "stable"


def _observations(trend: str, dominant_level: int | None) -> list[str]:
    observations = []
    if dominant_level is not None:
        observations.append(f"DOK {dominant_level} is the most frequent level.")
    if trend == "upward":
        observations.append("Recent interactions show an upward DOK trend.")
    elif trend == "downward":
        observations.append("Recent interactions show a downward DOK trend.")
    elif trend == "stable":
        observations.append("Recent interactions show a stable DOK trend.")
    else:
        observations.append("More interactions are needed to identify a DOK trend.")
    return observations


def analyze_cognitive_progression(interactions: list[dict]) -> dict:
    """Summarize DOK distribution, dominant level, and recent progression."""
    levels = _levels(interactions)
    distribution = build_dok_distribution(interactions)
    dominant_level = max(_DOK_LEVELS, key=lambda level: (distribution["counts"][str(level)], level)) if levels else None
    trend = _trend(levels)

    return {
        "analysis_version": _ANALYSIS_VERSION,
        "sample_size": len(levels),
        "dominant_level": dominant_level,
        "trend": trend,
        "distribution": distribution,
        "observations": _observations(trend, dominant_level),
    }
