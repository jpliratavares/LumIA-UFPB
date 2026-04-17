"""Run API from repository root."""
from pathlib import Path
import sys
import uvicorn

ROOT = Path(__file__).resolve().parent
API_ROOT = ROOT / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
