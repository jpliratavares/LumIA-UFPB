"""Smoke-test the runnable pre-DOK gate without downloading any model."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "predict_contextual.py"

def test_cli_abstains_without_checkpoint(tmp_path):
    history = tmp_path / "history.json"
    history.write_text("[]", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--history-json", str(history),
         "--thread-id", "new", "--text", "Por que isso acontece?",
         "--model-dir", str(tmp_path / "nonexistent-model")],
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["status"] == "abstain"
    assert output["dok"] is None
    assert output["context_ids"] == []
