"""Compatibility shim for legacy imports.

Provides `sync_service` from `apps/api/sigaa_sync_service.py`.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REAL_MODULE = ROOT / "apps" / "api" / "sigaa_sync_service.py"

if not REAL_MODULE.exists():
    raise ModuleNotFoundError(f"sigaa_sync_service backend module not found at: {REAL_MODULE}")

spec = importlib.util.spec_from_file_location("lumia_sigaa_sync_service", REAL_MODULE)
if spec is None or spec.loader is None:
    raise ModuleNotFoundError("Failed to load apps/api/sigaa_sync_service.py")

_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_mod)

sync_service = _mod.sync_service
SyncStatus = _mod.SyncStatus
FileInfo = _mod.FileInfo
CourseFiles = _mod.CourseFiles
SIGAASyncService = _mod.SIGAASyncService

__all__ = [
    "sync_service",
    "SyncStatus",
    "FileInfo",
    "CourseFiles",
    "SIGAASyncService",
]
