"""End-to-end: start button -> duplicate dialog -> decision -> generation."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def gun(namespace: str, gun_id: str) -> dict[str, str]:
    return {
        f"data/{namespace}/index/guns/{gun_id}.json": json.dumps({"type": "rifle"}),
        f"data/{namespace}/data/guns/{gun_id}_data.json": json.dumps({"ammo_amount": 30}),
    }


def pack(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def main() -> int:
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY for duplicate flow smoke test")
        return 0
    spec = importlib.util.spec_from_file_location("pl_dup_flow", ROOT / "ntlg_lootgen.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    from tlg_ui.duplicate_dialog import DuplicateDialog

    work = Path(tempfile.mkdtemp(prefix="pl-dup-flow-"))
    try:
        tacz = work / "tacz"
        tacz.mkdir()
        pack(tacz / "原包.zip", gun("alpha", "a1"))
        pack(tacz / "副本.zip", gun("alpha", "a1"))
        pack(tacz / "别的包.zip", gun("beta", "b1"))
        default_gun = tacz / "tacz_default_gun" / "data" / "tacz" / "index" / "guns"
        default_gun.mkdir(parents=True)
        (default_gun / "p.json").write_text('{"type":"pistol"}', encoding="utf-8")
        datapack = work / "saves" / "Summit" / "datapacks" / "dp"
        (datapack / "data").mkdir(parents=True)
        (datapack / "pack.mcmeta").write_text('{"pack":{"pack_format":15}}', encoding="utf-8")
        module.get_saves_directory = lambda: str(work / "saves")
        os.environ["PULSES_LOOM_SETTINGS"] = str(work / "settings.json")

        app = module.LootTableGeneratorGUI()
        app.source_dir = str(tacz)
        app.saves_list = ["Summit"]
        app.current_save.set("Summit")
        app.current_datapack.set("dp")
        app.update_output_paths()
        app.thread_count_var.set("1")
        app.backend.reveal = lambda _path: True

        raw, _supplements = module.find_duplicate_packages(str(tacz))
        assert raw, "fixture should contain a duplicate pair"
        copy_path = next(iter(next(iter(raw.values()))[0][1]))
        assert Path(copy_path).exists()

        seen = {"dialog": False}
        shot_dir = os.environ.get("PULSES_LOOM_SHOT_DIR")

        def grab(widget, name, full_screen=False):
            if not shot_dir:
                return
            try:
                os.makedirs(shot_dir, exist_ok=True)
                from PIL import ImageGrab
                app.root.update_idletasks()
                if full_screen:
                    ImageGrab.grab().save(os.path.join(shot_dir, name))
                    return
                x, y = widget.winfo_rootx(), widget.winfo_rooty()
                ImageGrab.grab(bbox=(x, y, x + widget.winfo_width(), y + widget.winfo_height())).save(
                    os.path.join(shot_dir, name)
                )
            except Exception:
                pass

        def answer():
            dialogs = [
                w for w in app.root.winfo_children()
                if isinstance(w, DuplicateDialog) and getattr(w, "_ready", False)
            ]
            if not dialogs:
                app.root.after(50, answer)
                return
            dialog = dialogs[0]
            # CTkToplevel withdraws/re-shows itself while painting the Windows
            # titlebar; wait until the dialog is really on screen before
            # grabbing evidence.  Reading geometry while it is withdrawn
            # returned the main window in the v1.4.4 screenshot.
            dialog.update()
            if not (dialog.winfo_ismapped() and dialog.winfo_viewable()):
                seen["waiting"] = seen.get("waiting", 0) + 1
                if seen["waiting"] < 40:
                    app.root.after(50, answer)
                    return
                seen["visible"] = False
            else:
                seen["visible"] = True
            seen["dialog"] = True
            seen["geometry"] = [
                dialog.winfo_rootx(), dialog.winfo_rooty(),
                dialog.winfo_width(), dialog.winfo_height(),
            ]
            for path, variable in dialog._rows:
                variable.set("删除" if path == copy_path else "忽略")
            grab(dialog, "duplicate-dialog.png")
            grab(dialog, "duplicate-dialog-screen.png", full_screen=True)
            if shot_dir:
                try:
                    import json
                    with open(os.path.join(shot_dir, "dialog-probe.json"), "w", encoding="utf-8") as handle:
                        json.dump({"visible": seen.get("visible"), "geometry": seen.get("geometry"),
                                   "waiting": seen.get("waiting", 0)}, handle, ensure_ascii=False)
                except Exception:
                    pass
            dialog._apply()

        app.sync_workbench()
        state = {"started": False}

        def poll_done():
            if app.is_processing:
                seen["processing"] = True
                app.root.after(120, poll_done)
                return
            state["started"] = True
            state["issue_text"] = app.issue_board.text()
            state["log_text"] = app.log_text.get("1.0", "end")
            state["gun_path"] = app.gun_loot_table_path
            state["guns"] = len(app.all_gun_results)
            grab(app.root, "duplicate-issues.png")
            app.root.after(120, app.root.destroy)

        app.root.after(100, app.start_button.invoke)
        app.root.after(200, answer)
        # Only start polling after the dialog has had time to close; otherwise
        # is_processing is still False before the worker even starts.
        app.root.after(900, poll_done)
        app.root.after(30000, app.root.destroy)  # safety timeout
        app.root.mainloop()

        assert seen["dialog"], "the duplicate dialog was never shown"
        assert seen.get("visible"), f"the duplicate dialog was not viewable: {seen}"
        assert not Path(copy_path).exists(), "delete must move the copy before processing"
        assert state["started"], "the run did not reach a finished state"
        assert state["gun_path"] and os.path.isfile(state["gun_path"])
        assert state["guns"], "generation should still create gun results"
        issue_text = state["issue_text"]
        assert "重复枪包" in issue_text, issue_text
        assert "删除 · 已移入回收站" in issue_text, issue_text
        log_text = state["log_text"]
        assert "实时读取" in log_text, log_text
        print("duplicate flow smoke PASS")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
