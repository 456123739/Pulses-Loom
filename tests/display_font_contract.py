"""The bundled Kai display face must load before the UI is built."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY for display font contract")
        return 0
    import tlg_ui  # noqa: F401  (adds vendor/ to sys.path)
    import tkinter.font as tkfont
    import ntlg_lootgen as core

    os.environ["PULSES_LOOM_SETTINGS"] = os.path.join(
        tempfile.mkdtemp(prefix="pl-font-"), "settings.json"
    )
    core.SAVES_ROOT_OVERRIDE = os.path.join(tempfile.gettempdir(), "pl-font-saves")
    app = core.LootTableGeneratorGUI()
    try:
        app.root.update()
        display = app.fonts.display
        print("display font:", display)
        problems = []
        if sys.platform in ("win32", "linux") and display != "Pulses Kai Display":
            problems.append(f"bundled Kai face did not load: {display!r}")
        if display not in tkfont.families(app.root):
            problems.append(f"display family not visible to Tk: {display!r}")
        probe = tkfont.Font(root=app.root, family=display, size=30)
        for text in ("运行日志", "问题", "设置", "战利品生成器"):
            if probe.measure(text) < 20:
                problems.append(f"display face cannot measure {text!r}")
        if problems:
            print("problems:", problems)
            return 1
        return 0
    finally:
        try:
            app.root.destroy()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
