from __future__ import annotations

DOK_LEVELS = (1, 2, 3, 4)


def dok_level_to_label(level: int) -> str:
    if level not in DOK_LEVELS:
        raise ValueError(f"Nível DOK inválido: {level}. Esperado 1–4.")
    return f"dok{level}"


def label_to_dok_level(label: str) -> int:
    normalized = label.strip().lower()
    if normalized.startswith("dok") and len(normalized) == 4 and normalized[3].isdigit():
        level = int(normalized[3])
        if level in DOK_LEVELS:
            return level
    raise ValueError(f"Rótulo DOK inválido: {label}")