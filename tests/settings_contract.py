"""Contract for portable appearance settings and day/night theme resolution."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tlg_ui import settings_store as store  # noqa: E402
from tlg_ui.theme import Palette, apply_theme  # noqa: E402


class Core:
    @staticmethod
    def get_runtime_path():
        return tempfile.gettempdir()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pl-settings-")) / "settings.json"
    os.environ["PULSES_LOOM_SETTINGS"] = str(tmp)
    try:
        assert store.load_settings(Core())["theme_mode"] == "auto"
        store.save_settings(Core(), {
            "theme_mode": "dark", "light_palette": "frost",
            "threads": "8", "lrtactical": False, "open_files": True,
            "blacklist_path": "/tmp/blacklist.txt",
        })
        loaded = store.load_settings(Core())
        assert loaded["theme_mode"] == "dark", loaded
        assert loaded["light_palette"] == "frost", loaded
        assert loaded["threads"] == "8", loaded
        assert loaded["blacklist_path"] == "/tmp/blacklist.txt", loaded
        assert store.resolve_theme({"theme_mode": "dark"}) == "midnight"
        assert store.resolve_theme({"theme_mode": "light", "light_palette": "frost"}) == "frost"
        # v1.3 warm-black night + neutral paper day (no more tinted "kraft" BG)
        apply_theme("midnight")
        assert Palette.BG == "#141312", Palette.BG
        assert Palette.SURFACE == "#1F1D1B", Palette.SURFACE
        apply_theme("ink")
        assert Palette.BG == "#F1F0EC", Palette.BG
        assert Palette.SURFACE == "#FFFFFF", Palette.SURFACE
        print("settings contract PASS")
        return 0
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        os.environ.pop("PULSES_LOOM_SETTINGS", None)


if __name__ == "__main__":
    raise SystemExit(main())
