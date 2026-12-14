"""Real CustomTkinter render test for the duplicate decision dialog."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    if not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY for duplicate dialog smoke test")
        return 0
    import tlg_ui  # noqa: F401  (adds vendor/ to sys.path)
    import customtkinter as ctk
    from tlg_ui.components import Segmented
    from tlg_ui.duplicate_dialog import DuplicateDialog
    from tlg_ui.theme import TypeBook, apply_theme

    apply_theme("ink")
    ctk.set_appearance_mode("light")
    root = ctk.CTk()
    root.geometry("900x600+0+0")
    root.update()
    fonts = TypeBook(root)

    # A 3-chip segmented control must not clip its last option (the old
    # CTkFrame default width of 200 did exactly that).
    variable = ctk.StringVar(value="忽略")
    segmented = Segmented(root, fonts, ["不是重复", "忽略", "删除"], variable, chip_width=72)
    segmented.pack()
    root.update()
    last = segmented._buttons["删除"]
    assert segmented.winfo_width() >= 4 + 3 * 72 + 8, segmented.winfo_width()
    assert last.winfo_x() + last.winfo_width() <= segmented.winfo_width(), "third chip is clipped"
    segmented.destroy()

    main_pack = "/tmp/packs/原包.zip"
    copy_a = "/tmp/packs/副本 A.zip"
    copy_b = "/tmp/packs/副本 B.zip"
    info = {"alpha": [(main_pack, [copy_a, copy_b])]}
    dialog = DuplicateDialog(root, fonts, info)
    root.update()

    assert len(dialog._rows) == 2
    assert dialog.result is None
    assert "2 个副本" in dialog.caption.cget("text"), dialog.caption.cget("text")
    assert all(var.get() == "忽略" for _path, var in dialog._rows), "safe default is 忽略"

    dialog._set_all("delete")
    assert all(var.get() == "删除" for _path, var in dialog._rows)
    assert "移入回收站 2" in dialog.summary.cget("text")

    dialog._rows[0][1].set("不是重复")
    assert "并入表 1" in dialog.summary.cget("text")
    dialog._apply()
    assert dialog.result == {copy_a: "keep", copy_b: "delete"}, dialog.result

    root.update()
    root.destroy()
    print("duplicate dialog smoke PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
