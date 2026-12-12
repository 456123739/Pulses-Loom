"""Small, portable settings store for the desktop client.

The current UI uses process-level design tokens, so a theme change is applied by
rebuilding the window (see ``ModernLootTableGUI._restart_with_theme``).  The
store stays deliberately simple: one human-readable JSON file next to the
green build.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

try:
    import darkdetect
except Exception:  # pragma: no cover - only on minimal environments
    darkdetect = None

DEFAULTS: dict[str, Any] = {
    "theme_mode": "auto",          # auto / light / dark
    "light_palette": "ink",        # ink / frost / celadon
    "threads": "4",
    "lrtactical": True,
    "open_files": False,
    "blacklist_path": "",
}
LIGHT_PALETTES = ("ink", "frost", "celadon")
THEME_MODES = ("auto", "light", "dark")


def settings_path(core) -> Path:
    override = os.environ.get("PULSES_LOOM_SETTINGS")
    if override:
        return Path(override)
    return Path(core.get_runtime_path()) / "pulses_loom_settings.json"


def load_settings(core) -> dict[str, Any]:
    result = dict(DEFAULTS)
    try:
        path = settings_path(core)
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                result.update(data)
    except Exception:
        pass
    if result.get("theme_mode") not in THEME_MODES:
        result["theme_mode"] = "auto"
    if result.get("light_palette") not in LIGHT_PALETTES:
        result["light_palette"] = "ink"
    if str(result.get("threads")) not in {"2", "4", "6", "8"}:
        result["threads"] = "4"
    result["lrtactical"] = bool(result.get("lrtactical", True))
    result["open_files"] = bool(result.get("open_files", False))
    if not isinstance(result.get("blacklist_path"), str):
        result["blacklist_path"] = ""
    return result


def save_settings(core, values: dict[str, Any]) -> None:
    try:
        path = settings_path(core)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def system_is_dark() -> bool:
    if darkdetect is None:
        return False
    try:
        return darkdetect.theme() == "Dark"
    except Exception:
        return False


def resolve_theme(settings: dict[str, Any], env_theme: str | None = None) -> str:
    """Return the palette key for the current settings/environment."""
    if env_theme in {"ink", "frost", "celadon", "midnight"}:
        return env_theme
    mode = settings.get("theme_mode", "auto")
    if mode == "dark":
        return "midnight"
    if mode == "light":
        return settings.get("light_palette", "ink")
    return "midnight" if system_is_dark() else settings.get("light_palette", "ink")
