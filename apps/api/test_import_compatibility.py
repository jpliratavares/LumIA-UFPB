import subprocess
import sys
from pathlib import Path


def test_app_main_imports_from_repository_root():
    repo_root = Path(__file__).resolve().parents[2]

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.main import app; print(app.title)",
        ],
        cwd=repo_root,
        text=True,
        capture_output=True,
        timeout=90,
    )

    assert result.returncode == 0, result.stderr
    assert "LumIA UFPB API" in result.stdout


def test_app_main_imports_from_api_directory():
    repo_root = Path(__file__).resolve().parents[2]

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.main import app; print(app.title)",
        ],
        cwd=repo_root / "apps" / "api",
        text=True,
        capture_output=True,
        timeout=90,
    )

    assert result.returncode == 0, result.stderr
    assert "LumIA UFPB API" in result.stdout
