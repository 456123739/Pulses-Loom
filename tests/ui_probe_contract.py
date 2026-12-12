"""Contract for the test-only UI probe used by Windows automation."""
from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    if not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY")
        return 0
    os.environ["PULSES_LOOM_UI_TEST"] = "1"
    os.environ["PULSES_LOOM_SETTINGS"] = os.path.join(tempfile.gettempdir(), "pl-probe-settings.json")
    sys.path.insert(0, ROOT)
    import ntlg_lootgen as core

    core.SAVES_ROOT_OVERRIDE = os.path.join(tempfile.gettempdir(), "pl-probe-saves")
    app = core.LootTableGeneratorGUI()
    problems = []
    try:
        app._publish_ui_probe()
        path = os.path.join(app.runtime_path, "ui_probe.json")
        data = json.load(open(path, encoding="utf-8"))
        if sorted(data.get("nav", {})) != ["工作台", "帮助", "日志", "设置"]:
            problems.append(f"nav keys: {sorted(data.get('nav', {}))}")
        if data.get("settings_open") is not False:
            problems.append("settings_open should start false")
        app.show_settings()
        app.root.update()
        if not json.load(open(path, encoding="utf-8")).get("settings_open"):
            problems.append("probe did not report the settings page")
        app.show_workbench()
        app.root.update()
        if json.load(open(path, encoding="utf-8")).get("settings_open"):
            problems.append("probe did not report returning to the workbench")
        print("ui probe:", {"nav": sorted(data.get("nav", {})), "theme": data.get("theme")})
        print("problems:", problems or "无")
        return 1 if problems else 0
    finally:
        try:
            app.root.destroy()
        except Exception:
            pass
        os.environ.pop("PULSES_LOOM_UI_TEST", None)
        os.environ.pop("PULSES_LOOM_SETTINGS", None)


if __name__ == "__main__":
    raise SystemExit(main())
