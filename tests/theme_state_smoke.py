"""Regression: switching theme must not lose workspace or result state."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixture", "tacz")


def panel_style(panel):
    return {
        "background": panel.cget("background"),
        "title": panel.itemcget(panel._title, "fill"),
        "landscape": panel.tk.call(str(panel.sky), "data", "-format", "ppm"),
    }


def panel_results(panel):
    return tuple(panel.itemcget(item, "text") for item in (panel._percent, *panel._counts))


def main() -> int:
    if not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY")
        return 0
    sys.path.insert(0, ROOT)
    import ntlg_lootgen as core

    tmp = tempfile.mkdtemp(prefix="pl-theme-")
    settings_file = os.path.join(tmp, "settings.json")
    os.environ["PULSES_LOOM_SETTINGS"] = settings_file
    try:
        # A dark system appearance would make the first switch a no-op.
        with open(settings_file, "w", encoding="utf-8") as handle:
            json.dump({"theme_mode": "light"}, handle)
        workspace = os.path.join(tmp, "pack")
        shutil.copytree(FIXTURE, os.path.join(workspace, "tacz"))
        datapack = os.path.join(workspace, "saves", "Summit", "datapacks", "nrg_maincontrol")
        os.makedirs(os.path.join(datapack, "data"))
        with open(os.path.join(datapack, "pack.mcmeta"), "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pack": {"pack_format": 15, "description": "theme smoke"}}))

        core.SAVES_ROOT_OVERRIDE = os.path.join(workspace, "saves")
        app = core.LootTableGeneratorGUI()
        try:
            app.backend.set_workspace(workspace)
            app.workspace_root = workspace
            app.source_dir = app.backend.source_dir
            app.current_save.set("Summit")
            app.current_datapack.set("nrg_maincontrol")
            app.blacklist_file_path = os.path.join(workspace, "tacz", "blacklist.txt")
            app.blacklist_file_var.set(app.blacklist_file_path)
            app.root.update()

            custom_source = app.source_dir
            custom_blacklist = app.blacklist_file_path
            app.all_gun_results = [("a:gun", 30, "AUTO", "rifle")]
            app.all_attachment_items = [{"id": "a:scope", "type": "scope"}]
            app.all_melee_items = [{"id": "a:knife"}]
            app.gun_loot_table_path = os.path.join(datapack, "data", "random_game", "loot_tables", "tacz_gun.json")
            app._set_progress(3, 3)
            app._set_metrics(1, 1, 1)
            day = panel_style(app.status_label)
            results = panel_results(app.status_label)

            app._on_theme_mode_change("夜间")
            app.root.update()
            problems = []
            night = panel_style(app.status_label)
            for field in day:
                if night[field] == day[field]:
                    problems.append(f"status panel {field} did not change at night")
            if panel_results(app.status_label) != results:
                problems.append("progress or counts lost in night mode")
            if app.theme_name != "midnight":
                problems.append(f"theme not applied: {app.theme_name}")
            if app.source_dir != custom_source:
                problems.append(f"source_dir lost: {app.source_dir}")
            if app.backend.source_dir != custom_source:
                problems.append(f"backend source_dir lost: {app.backend.source_dir}")
            if app.blacklist_file_path != custom_blacklist:
                problems.append(f"blacklist lost: {app.blacklist_file_path}")
            if app.status_label.cget("text") != "生成完成":
                problems.append(f"result view lost: {app.status_label.cget('text')}")

            app._on_theme_mode_change("白昼")
            app.root.update()
            if panel_style(app.status_label) != day:
                problems.append("daytime status panel not restored")
            if panel_results(app.status_label) != results:
                problems.append("progress or counts lost after switching back")
            if app.theme_name not in {"ink", "frost", "celadon"}:
                problems.append(f"light theme not applied: {app.theme_name}")
            if app.source_dir != custom_source:
                problems.append("source_dir lost after switching back")
            print("theme state:", {"theme": app.theme_name, "source": app.source_dir})
            print("problems:", problems or "无")
            return 1 if problems else 0
        finally:
            try:
                app.root.destroy()
            except Exception:
                pass
    finally:
        os.environ.pop("PULSES_LOOM_SETTINGS", None)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
