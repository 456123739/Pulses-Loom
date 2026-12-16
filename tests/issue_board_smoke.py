"""Render test for the issue page: responsive cards, one line per id, scroll."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def pump(root, seconds=0.35):
    deadline = time.time() + seconds
    while time.time() < deadline:
        root.update()
        time.sleep(0.02)


def main() -> int:
    if not os.environ.get("DISPLAY"):
        print("SKIP: no DISPLAY for issue board smoke test")
        return 0
    import tlg_ui  # noqa: F401  (adds vendor/ to sys.path)
    import customtkinter as ctk
    from tlg_ui.issue_board import IssueBoard
    from tlg_ui.issues import IssueBook
    from tlg_ui.theme import TypeBook, apply_theme

    apply_theme("ink")
    ctk.set_appearance_mode("light")
    root = ctk.CTk()
    root.geometry("1100x720+0+0")
    root.update()
    fonts = TypeBook(root)

    book = IssueBook()
    for index in range(3):
        book.add("type", f"mod:untyped_gun_{index}")
    long_id = "hugepack:" + "a_very_long_gun_identifier_" * 8
    book.add("ammo", long_id)
    for index in range(40):
        book.add("ammo", f"tacz:ammo_gun_{index}")
    for index in range(5):
        book.add("ammo_count", f"tacz:ammo_count_{index}")
    book.add("firemode", "tacz:firemode_gun_0")
    book.add("firemode", "tacz:firemode_gun_1")

    board = IssueBoard(root, fonts)
    board.pack(fill="both", expand=True, padx=20, pady=20)
    board.render(book)
    pump(root, 0.5)

    assert len(board._cards) == 4, len(board._cards)
    assert board._scroll is None, "four categories should use the equal-height grid"
    heights = [card.winfo_height() for card in board._cards.values()]
    assert min(heights) > 100, heights
    assert max(heights) - min(heights) <= 6, f"cards should share height equally: {heights}"

    for key, card in board._cards.items():
        assert card.text.cget("wrap") == "none", key
        assert card.text.winfo_ismapped(), key
        # One physical line per entry: joined with newlines and no wrap.
        row = int(card.text.index("end-1c").split(".")[0])
        assert row == book.count(key), (key, row, book.count(key))

    shot_dir = os.environ.get("PULSES_LOOM_SHOT_DIR")
    if shot_dir:
        try:
            os.makedirs(shot_dir, exist_ok=True)
            from PIL import ImageGrab
            root.update_idletasks()
            x, y = board.winfo_rootx(), board.winfo_rooty()
            ImageGrab.grab(
                bbox=(x, y, x + board.winfo_width(), y + board.winfo_height())
            ).save(os.path.join(shot_dir, "issue-board.png"))
        except Exception:
            pass

    # A short card should not show scrollbars; overflowing cards must.
    type_card = board._cards["type"]
    assert not type_card._hbar_shown and not type_card._vbar_shown, "short card bars"
    assert not type_card.hbar.winfo_ismapped() and not type_card.vbar.winfo_ismapped()

    ammo_card = board._cards["ammo"]
    assert ammo_card._hbar_shown and ammo_card._vbar_shown, "long ammo list should show both"
    assert ammo_card.hbar.winfo_ismapped() and ammo_card.vbar.winfo_ismapped()
    ammo_card.text.yview_moveto(0.5)
    assert ammo_card.text.yview()[0] > 0.0, "vertical scrolling is blocked"
    ammo_card.text.yview_moveto(0.0)
    ammo_card.text.xview_moveto(1.0)
    assert ammo_card.text.xview()[0] > 0.0, "horizontal scrolling is blocked"
    ammo_card.text.xview_moveto(0.0)

    # Incremental entries must append to the same card without a full rebuild.
    before = id(ammo_card)
    book.add("ammo", "tacz:late_arrival")
    board.render(book)
    pump(root, 0.2)
    assert id(board._cards["ammo"]) == before, "same key set must reuse cards"
    row = int(board._cards["ammo"].text.index("end-1c").split(".")[0])
    assert row == book.count("ammo")

    # A narrow, short window switches to one readable column in the outer
    # scroller.  This also proves old column weights are cleared when the
    # layout drops from two columns to one.
    root.geometry("860x600+0+0")
    pump(root, 0.4)
    assert board._columns == 1, board._columns
    assert board._scroll is not None, "short one-column board should scroll"
    page_width = board.winfo_width()
    for card in board._cards.values():
        assert card.winfo_width() > page_width - 80, (card.winfo_width(), page_width)
    root.geometry("1100x720+0+0")
    pump(root, 0.4)
    assert board._columns == 2 and board._scroll is None, "wide board should return to the grid"

    # A fifth category keeps cards readable and scrolls the board itself.
    book.add("texture", "pack:missing_texture")
    board.render(book)
    pump(root, 0.4)
    assert len(board._cards) == 5
    assert board._scroll is not None, "five categories should use the scrollable board"
    for card in board._cards.values():
        assert card.text.cget("wrap") == "none"

    root.destroy()
    print("issue board smoke PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
