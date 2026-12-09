from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Directory containing bundled read-only assets (e.g., static/)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    """Persistent writable directory for user settings & search history."""
    if is_frozen():
        appdata = os.environ.get("APPDATA") or str(Path.home())
        d = Path(appdata) / "SourceScout"
    else:
        d = Path(__file__).resolve().parent.parent / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_exe_path() -> Path | None:
    if not is_frozen():
        return None
    return Path(sys.executable).resolve()
