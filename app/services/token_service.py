import json
from pathlib import Path
from typing import Dict, Any

class TokenService:
    """Service for managing daily token usage per user."""
    def __init__(self):
        # repository root is two levels up from this file (app/services/token_service.py)
        self._limits_path = Path(__file__).resolve().parents[2] / "token_limits.json"

    def _load_limits(self) -> Dict[str, Any]:
        if not self._limits_path.is_file():
            return {}
        with open(self._limits_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_limits(self, data: Dict[str, Any]) -> None:
        with open(self._limits_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)

    def get_user_data(self, user_id: str) -> Dict[str, Any]:
        data = self._load_limits()
        user = data.get(user_id, {
            "last_reset_date": "",
            "usage_today": 0,
            "daily_limit": 100,
        })
        return user

    def increment_usage(self, user_id: str, amount: int = 1) -> int:
        data = self._load_limits()
        user = data.get(user_id, {
            "last_reset_date": "",
            "usage_today": 0,
            "daily_limit": 100,
        })
        user["usage_today"] = user.get("usage_today", 0) + amount
        data[user_id] = user
        self._save_limits(data)
        return user["usage_today"]

    def get_daily_limit(self, user_id: str) -> int:
        user = self.get_user_data(user_id)
        return user["daily_limit"]