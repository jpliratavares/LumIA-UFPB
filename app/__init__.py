"""Compatibility package for legacy imports like `app.main:app`.

Maps `app.*` to the real backend package in `apps/api/app`.
"""
from pathlib import Path

_pkg_dir = Path(__file__).resolve().parent
_real_pkg_dir = _pkg_dir.parent / "apps" / "api" / "app"

if _real_pkg_dir.exists():
    __path__.insert(0, str(_real_pkg_dir))  # type: ignore[name-defined]
