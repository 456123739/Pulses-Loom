"""Black-box smoke test for the modern customtkinter entry point.

Runs the real start button path (not just run_processing) against the synthetic
fixture, and asserts that the existing output contract is preserved.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixture", "tacz")


def main() -> int:
    if not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY for GUI smoke test")
        return 0
    spec = importlib.util.spec_from_file_location("tlg_modern_smoke", os.path.join(ROOT, "ntlg_lootgen.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    work = tempfile.mkdtemp(prefix="tlg-modern-ui-")
    try:
        os.environ["PULSES_LOOM_SETTINGS"] = os.path.join(work, "settings.json")
        module.SAVES_ROOT_OVERRIDE = os.path.join(work, "saves")
        datapack = os.path.join(module.SAVES_ROOT_OVERRIDE, "Summit", "datapacks", "nrg_maincontrol")
        os.makedirs(os.path.join(datapack, "data"), exist_ok=True)
        with open(os.path.join(datapack, "pack.mcmeta"), "w", encoding="utf-8") as handle:
            handle.write('{"pack":{"pack_format":15,"description":"modern smoke"}}')

        app = module.LootTableGeneratorGUI()
        app.source_dir = FIXTURE
        app.blacklist_file_path = os.path.join(FIXTURE, "blacklist.txt")
        app.blacklist_file_var.set(app.blacklist_file_path)
        app.current_save.set("Summit")
        app.current_datapack.set("nrg_maincontrol")
        app.update_output_paths()
        state: dict = {"done": False, "error": None}

        # Regression: the toast used a 200px-tall accent bar, which pushed its
        # labels outside the 58px frame.
        app.toast.show("toast probe", "ERROR", 200)
        app.root.update()
        toast_top = app.toast.winfo_rooty()
        toast_bottom = toast_top + app.toast.winfo_height()
        text_top = app.toast.text.winfo_rooty()
        if not (toast_top <= text_top < toast_bottom):
            print("FAIL: toast text is outside the toast frame")
            return 1
        app.toast.place_forget()

        # New Phase 1 page: the inventory drawer is separate from the console
        # and can be opened without starting a generation job.
        app.open_inventory()
        app.root.update()
        if not app.inventory_drawer.is_open:
            print("FAIL: inventory drawer did not open")
            return 1
        app.inventory_drawer.close()

        # Settings is a real page, not another drawer; its close animation must
        # return to the workbench without leaving a cover frame behind.
        app.show_settings()
        app.root.update()
        if not app.settings_page.winfo_ismapped():
            print("FAIL: settings page did not open")
            return 1
        app.show_workbench()
        app.root.update()

        # Regression: the v6 callback passed the event tuple as a single arg.
        app.is_processing = True
        app.update_progress(("extract_start", "probe.zip", 3, 1))
        if app._progress.get("total") != 3:
            print("FAIL: tuple-form progress event was not unpacked")
            return 1
        app.is_processing = False

        def poll():
            if app.is_processing:
                app.root.after(120, poll)
                return
            state["done"] = True
            state["guns"] = len(app.all_gun_results)
            state["attachments"] = len(app.all_attachment_items)
            state["types"] = sorted(app.type_loot_tables)
            state["status"] = app.status_label.cget("text")
            state["packages"] = app.total_packages
            state["processed"] = app.total_processed
            app.root.after(150, app.root.destroy)

        app.select_all_button.invoke()
        if app.start_button.cget("state") != "disabled":
            print("FAIL: generation enabled with all tables deselected")
            return 1
        app.select_all_button.invoke()
        app.start_button.invoke()
        app.root.after(200, poll)
        app.root.after(30000, app.root.destroy)  # safety timeout
        app.root.mainloop()

        expected_types = {"dmr", "mg", "rifle", "rpg", "shotgun", "smg", "sniper"}
        problems = []
        if not state.get("done"):
            problems.append("GUI did not finish within 30s")
        if state.get("status") != "生成完成":
            problems.append(f"unexpected workbench status: {state.get('status')}")
        if state.get("guns") != 11:
            problems.append(f"expected 11 guns, got {state.get('guns')}")
        if state.get("attachments") != 7:
            problems.append(f"expected 7 attachments, got {state.get('attachments')}")
        if set(state.get("types", [])) != expected_types:
            problems.append(f"type tables differ: {state.get('types')}")
        if state.get("packages") != 3 or state.get("processed") != 3:
            problems.append(f"package progress did not complete: {state.get('processed')}/{state.get('packages')}")
        print("modern start result:", state)
        print("problems:", problems or "无")
        return 1 if problems else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
