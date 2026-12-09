from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import AppSettings
from .paths import get_data_dir

DATA_DIR = get_data_dir()

SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"


def load_settings() -> AppSettings:
    if not SETTINGS_FILE.exists():
        return AppSettings()
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return AppSettings(**raw)
    except Exception:
        return AppSettings()


def save_settings(settings: AppSettings) -> AppSettings:
    SETTINGS_FILE.write_text(
        json.dumps(settings.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return settings


def mask_secret(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 8:
        return "*" * len(val)
    return val[:4] + "*" * (len(val) - 8) + val[-4:]


def get_public_settings(settings: AppSettings) -> dict[str, Any]:
    data = settings.model_dump()
    for key in (
        "gemini_api_key",
        "openai_api_key",
        "serper_api_key",
        "tavily_api_key",
        "youtube_api_key",
    ):
        data[f"{key}_set"] = bool(data[key])
        data[f"{key}_masked"] = mask_secret(data[key])
        data[key] = ""
    return data


def load_history() -> list[dict[str, Any]]:
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def append_history(entry: dict[str, Any], limit: int = 20) -> None:
    items = load_history()
    items = [x for x in items if x.get("session_id") != entry.get("session_id")]
    items.insert(0, entry)
    HISTORY_FILE.write_text(
        json.dumps(items[:limit], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
