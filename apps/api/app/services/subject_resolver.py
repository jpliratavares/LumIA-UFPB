"""Canonical subject resolution for teacher and student analytics scope."""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class SubjectResolution:
    raw_subject: str
    subject_key: str
    subject_ref: str
    display_name: str
    sigaa_code: str | None
    class_section: str | None


_SIGAA_PREFIX_RE = re.compile(r"^(?P<code>\d+)_-_")
_SIGAA_CLASS_RE = re.compile(r"_-_(?P<section>T\d+)$", re.IGNORECASE)


def _strip_accents(value: str) -> str:
    value = value.replace("Ã¡", "á")
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    )


def canonical_subject_key(raw_subject: str) -> str:
    value = _strip_accents((raw_subject or "").strip())
    value = value.replace(" - ", "_-_")
    value = _SIGAA_PREFIX_RE.sub("", value)
    value = _SIGAA_CLASS_RE.sub("", value)
    value = value.replace("-", "_")
    value = re.sub(r"\s+", "_", value)
    value = value.upper()
    value = re.sub(r"[^A-Z0-9_]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value


def _display_name(subject_key: str) -> str:
    return " ".join(part.capitalize() for part in subject_key.split("_") if part)


def _subject_ref(
    subject_key: str,
    sigaa_code: str | None,
    class_section: str | None,
) -> str:
    if not sigaa_code and not class_section:
        return subject_key
    return f"{subject_key}--{sigaa_code or 'NO_CODE'}--{class_section or 'NO_SECTION'}"


def resolve_subject(raw_subject: str) -> SubjectResolution:
    raw = (raw_subject or "").strip()
    normalized = _strip_accents(raw).replace(" - ", "_-_")
    normalized = re.sub(r"\s+", "_", normalized).upper()
    code_match = _SIGAA_PREFIX_RE.search(normalized)
    class_match = _SIGAA_CLASS_RE.search(normalized)
    subject_key = canonical_subject_key(raw)
    return SubjectResolution(
        raw_subject=raw,
        subject_key=subject_key,
        subject_ref=_subject_ref(
            subject_key,
            code_match.group("code") if code_match else None,
            class_match.group("section").upper() if class_match else None,
        ),
        display_name=_display_name(subject_key),
        sigaa_code=code_match.group("code") if code_match else None,
        class_section=class_match.group("section").upper() if class_match else None,
    )


def same_subject(left: str, right: str) -> bool:
    left_resolution = resolve_subject(left)
    right_resolution = resolve_subject(right)
    if not (
        left_resolution.subject_key
        and left_resolution.subject_key == right_resolution.subject_key
    ):
        return False
    if (
        left_resolution.sigaa_code
        and left_resolution.class_section
        and right_resolution.sigaa_code
        and right_resolution.class_section
    ):
        return (
            left_resolution.sigaa_code == right_resolution.sigaa_code
            and left_resolution.class_section == right_resolution.class_section
        )
    return True


def dedupe_subjects(raw_subjects: list[str]) -> list[SubjectResolution]:
    resolved: list[SubjectResolution] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    for raw_subject in raw_subjects:
        subject = resolve_subject(raw_subject)
        reference = (subject.subject_key, subject.sigaa_code, subject.class_section)
        if not subject.subject_key or reference in seen:
            continue
        seen.add(reference)
        resolved.append(subject)
    return resolved
