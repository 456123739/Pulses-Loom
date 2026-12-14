"""Independent, per-category issue panels for the 问题 tab.

Each issue category gets its own card with its own scrollable list.  Rows are
never wrapped: a long gun id stays on one line and the card scrolls
horizontally, which keeps the column width predictable instead of letting one
long id turn into a variable-height paragraph.

Layout choice:
* Up to four categories: each card takes an equal share of the available
  height (grid rows use one ``uniform`` group), so every category is visible
  at once and each list scrolls on its own.
* More than four: the cards keep a readable fixed height and the board itself
  scrolls vertically.  No category silently disappears.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

import customtkinter as ctk

from .issues import IssueBook
from .theme import (
    Palette,
    TypeBook,
    RADIUS_SM,
    FS_HEADING,
    FS_MICRO,
    FS_ROW,
)

MAX_GRID_CARDS = 4
SCROLLING_CARD_ROWS = 4
EMPTY_TEXT = "还没有需要核对的问题。\n运行生成后，问题会按类别列在这里。"


class _IssueCard(ctk.CTkFrame):
    """One category: a heading, a count and a scrollable monospace list."""

    def __init__(self, master, fonts: TypeBook, category, entries, text_font, fixed_height: bool):
        super().__init__(master, fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_SM)
        self.category = category
        self._text_font = text_font
        self._shown = 0
        self._fixed_height = fixed_height
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0 if fixed_height else 1)

        head = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=(12, 10), pady=(8, 4))
        head.grid_columnconfigure(0, weight=1)
        colour = getattr(Palette, category.tone, Palette.MUTED)
        self.title_label = ctk.CTkLabel(
            head, text=category.title, anchor="w", height=24,
            font=fonts.font(FS_HEADING, "bold", cjk=True), text_color=colour,
        )
        self.title_label.grid(row=0, column=0, sticky="w")
        self.count_label = ctk.CTkLabel(
            head, text="", anchor="e", height=24,
            font=fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
        )
        self.count_label.grid(row=0, column=1, sticky="e", padx=(8, 0))

        # A plain Tk Text is the one widget that gives us wrap="none" together
        # with independent x/y scrolling.  CTkTextbox cannot do horizontal
        # scrolling and forbids tag fonts.
        self.text = tk.Text(
            self, wrap="none", font=text_font, height=SCROLLING_CARD_ROWS if fixed_height else 1,
            width=1,  # the card decides the row width; never let a long id widen the panel
            bg=Palette.SURFACE_ALT, fg=colour, bd=0, relief="flat", highlightthickness=0,
            padx=12, pady=2, cursor="xterm",
            selectbackground=Palette.SIGNAL_SOFT, selectforeground=Palette.INK,
        )
        self.text.grid(row=1, column=0, sticky="nsew")
        self.vbar = ctk.CTkScrollbar(
            self, width=8, orientation="vertical", command=self.text.yview,
            fg_color=Palette.SURFACE_ALT, button_color=Palette.HAIRLINE_STRONG,
            button_hover_color=Palette.MUTED, corner_radius=4, border_spacing=0,
        )
        self.vbar.grid(row=1, column=1, rowspan=2, sticky="ns", padx=(2, 6), pady=(2, 6))
        self.hbar = ctk.CTkScrollbar(
            self, height=8, orientation="horizontal", command=self.text.xview,
            fg_color=Palette.SURFACE_ALT, button_color=Palette.HAIRLINE_STRONG,
            button_hover_color=Palette.MUTED, corner_radius=4, border_spacing=0,
        )
        self.hbar.grid(row=2, column=0, sticky="ew", padx=(6, 0), pady=(0, 4))
        self.text.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.set_entries(entries, reset=True)

    def set_entries(self, entries, reset: bool = False):
        entries = list(entries)
        if reset or len(entries) < self._shown:
            self._shown = 0
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.configure(state="disabled")
        if len(entries) > self._shown:
            new_lines = entries[self._shown:]
            self.text.configure(state="normal")
            if self._shown:
                self.text.insert("end", "\n")
            self.text.insert("end", "\n".join(new_lines))
            self.text.configure(state="disabled")
            self._shown = len(entries)
        self.count_label.configure(text=f"{len(entries)} 条")


class IssueBoard(ctk.CTkFrame):
    """Container that lays out one _IssueCard per non-empty category."""

    def __init__(self, master, fonts: TypeBook):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._book: IssueBook | None = None
        self._cards: dict[str, _IssueCard] = {}
        self._keys: tuple[str, ...] = ()
        self._layout_rows = 1
        self._scroll = None

        scale = self._get_widget_scaling()
        pixel_size = -max(9, round(FS_ROW * scale))
        root = self.winfo_toplevel()
        self._mono_font = tkfont.Font(root=root, family=fonts.mono, size=pixel_size)
        self._cjk_font = tkfont.Font(root=root, family=fonts.cjk, size=pixel_size)
        self._show_empty()

    # ------------------------------------------------------------------ data
    def text(self) -> str:
        return self._book.as_text() if self._book is not None else ""

    def render(self, book: IssueBook):
        self._book = book
        sections = list(book.sections())
        keys = tuple(category.key for category, _entries in sections)
        if keys != self._keys:
            self._rebuild(sections)
            self._keys = keys
            return
        for category, entries in sections:
            card = self._cards.get(category.key)
            if card is not None:
                card.set_entries(entries)

    # ---------------------------------------------------------------- layout
    def _reset_rows(self):
        for row in range(self._layout_rows):
            self.grid_rowconfigure(row, weight=0)
        self._layout_rows = 1

    def _show_empty(self):
        for child in list(self.winfo_children()):
            child.destroy()
        self._cards = {}
        self._scroll = None
        self._reset_rows()
        label = ctk.CTkLabel(
            self, text=EMPTY_TEXT, anchor="center", justify="center",
            font=self.fonts.font(FS_ROW, cjk=True), text_color=Palette.MUTED,
        )
        label.grid(row=0, column=0, sticky="nsew")
        self.grid_rowconfigure(0, weight=1)
        self._layout_rows = 1

    def _rebuild(self, sections):
        for child in list(self.winfo_children()):
            child.destroy()
        self._cards = {}
        self._scroll = None
        self._reset_rows()
        if not sections:
            self._show_empty()
            return

        if len(sections) <= MAX_GRID_CARDS:
            # Equal shares of the available height: all four categories are on
            # screen at once and each list scrolls independently.
            for index, (category, entries) in enumerate(sections):
                card = self._make_card(self, category, entries, fixed_height=False)
                card.grid(row=index, column=0, sticky="nsew", pady=(0, 8))
                self.grid_rowconfigure(index, weight=1, uniform="issues")
            self._layout_rows = max(1, len(sections))
            return

        # More than four categories: keep every card readable and scroll the
        # board itself instead of crushing four entries into a sliver.
        self._scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=Palette.CONSOLE_LINE,
            scrollbar_button_hover_color=Palette.MUTED,
        )
        self._scroll.grid(row=0, column=0, sticky="nsew")
        self._scroll.grid_columnconfigure(0, weight=1)
        for index, (category, entries) in enumerate(sections):
            card = self._make_card(self._scroll, category, entries, fixed_height=True)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 8))
        self.grid_rowconfigure(0, weight=1)
        self._layout_rows = 1

    def _make_card(self, parent, category, entries, fixed_height: bool) -> _IssueCard:
        # Gun ids are identifiers (monospace); duplicate/supplement rows are
        # filenames plus Chinese decisions, so they use the CJK face.
        cjk = category.key in {"duplicate", "supplement", "other"}
        font = self._cjk_font if cjk else self._mono_font
        card = _IssueCard(parent, self.fonts, category, entries, font, fixed_height)
        self._cards[category.key] = card
        return card
