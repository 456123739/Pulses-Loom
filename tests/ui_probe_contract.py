"""Contract for the test-only UI probe used by Windows automation."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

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
        app.root.update()  # Windows maps the CTk root on its first event loop.
        app._publish_ui_probe()
        path = Path(app.runtime_path) / "ui_probe.json"

        def read_probe():
            return json.loads(path.read_text(encoding="utf-8"))

        def check_point(actions, name):
            point = actions.get(name)
            if not (isinstance(point, list) and len(point) == 2 and
                    all(isinstance(n, (int, float)) and 0 < n < 1 for n in point)):
                problems.append(f"invalid {name} position: {point}")

        def wait_for_drawer(opened):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                app.root.update()
                actions = read_probe().get("actions", {})
                if ("close_inventory" in actions) == opened:
                    return actions
                time.sleep(0.02)
            problems.append(f"inventory probe did not reach open={opened}")
            return {}

        data = read_probe()
        if sorted(data.get("nav", {})) != ["工作台", "帮助", "日志", "设置", "问题"]:
            problems.append(f"nav keys: {sorted(data.get('nav', {}))}")
        if data.get("settings_open") is not False:
            problems.append("settings_open should start false")
        actions = data.get("actions", {})
        check_point(actions, "inventory")
        check_point(actions, "start")
        if "close_inventory" in actions:
            problems.append("inventory drawer should start closed")
        app.open_inventory()
        check_point(wait_for_drawer(True), "close_inventory")
        app.inventory_drawer.close()
        check_point(wait_for_drawer(False), "start")
        app.show_settings()
        app.root.update()
        if not read_probe().get("settings_open"):
            problems.append("probe did not report the settings page")
        app.show_workbench()
        app.root.update()
        if read_probe().get("settings_open"):
            problems.append("probe did not report returning to the workbench")
        app.open_console()
        app.root.update()
        if read_probe().get("page") != "日志":
            problems.append(f"log page not reported: {read_probe().get('page')}")
        app.open_issues()
        app.root.update()
        if read_probe().get("page") != "问题":
            problems.append(f"issue page not reported: {read_probe().get('page')}")
        app.show_workbench()
        app.root.update()
        if read_probe().get("page") != "workbench":
            problems.append(f"workbench not reported: {read_probe().get('page')}")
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
