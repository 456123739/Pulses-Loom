"""Per-category issue panels for the 问题 page.

Each category is a card in a responsive two-column grid.  Lists never wrap: a
long gun id stays on one line and scrolls horizontally.  Scrollbars only
appear when a list actually overflows, which keeps the page quiet enough to
read and still makes every list scrollable.

Layout policy:
* up to four categories: all cards share the available height at once;
* more than four: cards keep a readable height and the board scrolls;
* narrow pages (under 900 logical px) use one column.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

import customtkinter as ctk

from .components import TechCard
from .issues import IssueBook
from .theme import (
    Palette,
    TypeBook,
    RADIUS_SM,
    RADIUS_PILL,
    FS_HEADING,
    FS_MICRO,
    FS_ROW,
    FS_HERO,
)

TWO_COLUMN_WIDTH = 900
MAX_GRID_CARDS = 4
MIN_GRID_ROW_HEIGHT = 150
SCROLLING_CARD_ROWS = 5
EMPTY_TEXT = "还没有问题"
EMPTY_CAPTION = "运行一次生成后，缺失贴图、弹药异常和重复包会按类别出现在这里。"


class _IssueCard(TechCard):
    """One category: a calm card, a colour token, and a single-line list."""

    def __init__(self, master, fonts: TypeBook, category, entries, text_font, fixed_height: bool):
        super().__init__(master, fonts, padding=0, elevation=0.85, inset=10)
        self.category = category
        self._text_font = text_font
        self._shown = 0
        self._fixed_height = fixed_height
        self._entries: list[str] = []
        self._hbar_shown = True
        self._vbar_shown = True
        self._measure_pending = False
        self._measuring = False
        self._measure_retry = 0
        self.inner.grid_columnconfigure(0, weight=1)
        self.inner.grid_rowconfigure(0, weight=1)

        content = ctk.CTkFrame(self.inner, fg_color="transparent", corner_radius=0)
        content.grid(row=0, column=0, sticky="nsew", padx=18, pady=16)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(1, weight=0 if fixed_height else 1)
        self.content = content

        tone = getattr(Palette, category.tone, Palette.MUTED)
        head = ctk.CTkFrame(content, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        head.grid_columnconfigure(1, weight=1)
        dot = ctk.CTkFrame(head, width=8, height=8, corner_radius=4, fg_color=tone)
        dot.grid(row=0, column=0, padx=(0, 8))
        self.title_label = ctk.CTkLabel(
            head, text=category.title, anchor="w", height=24,
            font=fonts.font(FS_HEADING, "bold", cjk=True), text_color=tone,
        )
        self.title_label.grid(row=0, column=1, sticky="w")
        self.count_label = ctk.CTkLabel(
            head, text="", anchor="e", height=22,
            font=fonts.font(FS_MICRO, cjk=True), text_color=Palette.INK_SOFT,
            fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_PILL, padx=10,
        )
        self.count_label.grid(row=0, column=2, sticky="e", padx=(8, 0))

        well = ctk.CTkFrame(content, fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_SM)
        well.grid(row=1, column=0, sticky="nsew")
        well.grid_columnconfigure(0, weight=1)
        well.grid_rowconfigure(0, weight=1)

        # A plain Tk Text is the one widget that gives us wrap="none" together
        # with independent x/y scrolling.  Its width is deliberately 1 so the
        # card, not a long id, decides the row width.
        self.text = tk.Text(
            well, wrap="none", font=text_font, width=1,
            height=SCROLLING_CARD_ROWS if fixed_height else 1,
            bg=Palette.SURFACE_ALT, fg=Palette.INK_SOFT,
            bd=0, relief="flat", highlightthickness=0,
            padx=12, pady=8, cursor="xterm",
            insertbackground=Palette.INK_SOFT,
            selectbackground=Palette.SIGNAL_SOFT, selectforeground=Palette.INK,
        )
        self.text.grid(row=0, column=0, sticky="nsew")
        self.vbar = ctk.CTkScrollbar(
            well, width=7, orientation="vertical", command=self.text.yview,
            fg_color=Palette.SURFACE_ALT, button_color=Palette.HAIRLINE_STRONG,
            button_hover_color=Palette.MUTED, corner_radius=3, border_spacing=0,
        )
        self.vbar.grid(row=0, column=1, rowspan=2, sticky="ns", padx=(2, 5), pady=(5, 5))
        self.hbar = ctk.CTkScrollbar(
            well, height=7, orientation="horizontal", command=self.text.xview,
            fg_color=Palette.SURFACE_ALT, button_color=Palette.HAIRLINE_STRONG,
            button_hover_color=Palette.MUTED, corner_radius=3, border_spacing=0,
        )
        self.hbar.grid(row=1, column=0, sticky="ew", padx=(5, 0), pady=(0, 4))
        self.text.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Map>", self._on_configure, add="+")
        self.set_entries(entries, reset=True)

    # --------------------------------------------------------------- content
    def set_entries(self, entries, reset: bool = False):
        entries = list(entries)
        self._entries = entries
        if self._fixed_height:
            # A short category should not waste a card-sized empty well.
            rows = min(SCROLLING_CARD_ROWS, max(1, len(entries)))
            if int(self.text.cget("height")) != rows:
                self.text.configure(height=rows)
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
        self._schedule_measure()

    # -------------------------------------------------------- scrollbars
    def _on_configure(self, _event=None):
        self._schedule_measure()

    def _schedule_measure(self, delay: int = 0):
        if self._measure_pending:
            return
        self._measure_pending = True
        try:
            if delay:
                self.after(delay, self._measure_scrollbars)
            else:
                self.after_idle(self._measure_scrollbars)
        except Exception:
            self._measure_pending = False

    def _measure_scrollbars(self):
        self._measure_pending = False
        if self._measuring or not self._entries:
            return
        try:
            mapped = self.winfo_ismapped() and self.text.winfo_ismapped()
            text_w = self.text.winfo_width() if mapped else 0
            text_h = self.text.winfo_height() if mapped else 0
        except Exception:
            mapped, text_w, text_h = False, 0, 0
        if not mapped or text_w < 8 or text_h < 8:
            # The card is created before its page/canvas maps it.  Retry a few
            # times; once the geometry is real the decision is deterministic.
            self._measure_retry += 1
            if self._measure_retry <= 8:
                self._schedule_measure(80)
            return
        self._measure_retry = 0
        self._measuring = True
        try:
            frame_w = 12 * 2
            frame_h = 8 * 2
            vbar_space = self.vbar.winfo_reqwidth() + 7
            hbar_space = self.hbar.winfo_reqheight() + 4
            # Work from the space available when both scrollbars are hidden.
            full_w = text_w + (vbar_space if self._vbar_shown else 0)
            full_h = text_h + (hbar_space if self._hbar_shown else 0)
            content_w = max(self._text_font.measure(line) for line in self._entries)
            content_h = len(self._entries) * self._text_font.metrics("linespace")
            need_h, need_v = False, False
            for _ in range(4):
                avail_w = full_w - frame_w - (vbar_space if need_v else 0)
                avail_h = full_h - frame_h - (hbar_space if need_h else 0)
                new_h = content_w + 2 > avail_w
                new_v = content_h > avail_h
                if (new_h, new_v) == (need_h, need_v):
                    break
                need_h, need_v = new_h, new_v
            changed = False
            if need_h != self._hbar_shown:
                self._hbar_shown = need_h
                if need_h:
                    self.hbar.grid()
                else:
                    self.hbar.grid_remove()
                changed = True
            if need_v != self._vbar_shown:
                self._vbar_shown = need_v
                if need_v:
                    self.vbar.grid()
                else:
                    self.vbar.grid_remove()
                changed = True
            if changed:
                # Re-check once the freed space has been applied.  Content-based
                # decisions converge; they do not depend on the current view
                # fractions, which was the source of an event feedback loop.
                self._schedule_measure()
        finally:
            self._measuring = False


class IssueBoard(ctk.CTkFrame):
    """Grid/scroll container around the category cards."""

    def __init__(self, master, fonts: TypeBook):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._book: IssueBook | None = None
        self._cards: dict[str, _IssueCard] = {}
        self._keys: tuple[str, ...] = ()
        self._columns = 2
        self._grid_mode = True
        self._scroll = None
        self._layout_rows = 1
        self._layout_pending = False

        scale = self._get_widget_scaling()
        pixel_size = -max(9, round(FS_ROW * scale))
        root = self.winfo_toplevel()
        self._mono_font = tkfont.Font(root=root, family=fonts.mono, size=pixel_size)
        self._cjk_font = tkfont.Font(root=root, family=fonts.cjk, size=pixel_size)
        self._show_empty()
        self.bind("<Configure>", self._on_configure, add="+")

    # ------------------------------------------------------------------ data
    def text(self) -> str:
        return self._book.as_text() if self._book is not None else ""

    def render(self, book: IssueBook):
        self._book = book
        sections = list(book.sections())
        keys = tuple(category.key for category, _entries in sections)
        columns = self._column_count()
        grid_mode = self._grid_fits(sections, columns)
        if keys != self._keys or columns != self._columns or grid_mode != self._grid_mode:
            self._keys = keys
            self._columns = columns
            self._grid_mode = grid_mode
            self._rebuild(sections)
            return
        for category, entries in sections:
            card = self._cards.get(category.key)
            if card is not None:
                card.set_entries(entries)

    def _column_count(self) -> int:
        width = 0
        try:
            if self.winfo_ismapped():
                width = self.winfo_width() / self._get_widget_scaling()
        except Exception:
            width = 0
        if not width:
            return self._columns
        return 2 if width >= TWO_COLUMN_WIDTH else 1

    def _grid_fits(self, sections, columns: int) -> bool:
        if len(sections) > MAX_GRID_CARDS:
            return False
        rows = (len(sections) + max(1, columns) - 1) // max(1, columns)
        if rows <= 1:
            return True
        height = 0
        try:
            if self.winfo_ismapped():
                height = self.winfo_height() / self._get_widget_scaling()
        except Exception:
            height = 0
        if not height:
            return True
        return rows * MIN_GRID_ROW_HEIGHT <= height

    # ---------------------------------------------------------------- layout
    def _on_configure(self, _event=None):
        if self._layout_pending or self._book is None:
            return
        sections = list(self._book.sections())
        columns = self._column_count()
        grid_mode = self._grid_fits(sections, columns)
        if columns == self._columns and grid_mode == self._grid_mode:
            return
        self._layout_pending = True
        try:
            self.after_idle(self._relayout)
        except Exception:
            self._layout_pending = False

    def _relayout(self):
        self._layout_pending = False
        if self._book is None:
            return
        sections = list(self._book.sections())
        self._columns = self._column_count()
        self._grid_mode = self._grid_fits(sections, self._columns)
        # Rebuild cards when the page changes from one to two columns.  The
        # card objects cannot be re-parented between the grid and the scroll
        # container, so a fresh build is simpler and only happens on resize.
        self._keys = ()
        self.render(self._book)

    def _reset_rows(self):
        for row in range(max(self._layout_rows, 1)):
            self.grid_rowconfigure(row, weight=0, uniform="")
        for col in range(1, 4):
            self.grid_columnconfigure(col, weight=0, uniform="")
        self.grid_columnconfigure(0, weight=1, uniform="")
        self._layout_rows = 1

    def _show_empty(self):
        for child in list(self.winfo_children()):
            child.destroy()
        self._cards = {}
        self._scroll = None
        self._reset_rows()
        card = TechCard(self, self.fonts, padding=0, elevation=0.8, inset=12)
        card.grid(row=0, column=0, sticky="nsew")
        card.inner.grid_columnconfigure(0, weight=1)
        card.inner.grid_rowconfigure(0, weight=1)
        body = ctk.CTkFrame(card.inner, fg_color="transparent", corner_radius=0)
        body.grid(row=0, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        body.grid_rowconfigure(4, weight=1)
        accent = ctk.CTkFrame(body, width=30, height=3, corner_radius=2, fg_color=Palette.ACTION)
        accent.grid(row=1, column=0, pady=(0, 18))
        accent.grid_propagate(False)
        ctk.CTkLabel(
            body, text=EMPTY_TEXT, anchor="center", height=42,
            font=self.fonts.font(FS_HERO, "normal", display=True), text_color=Palette.INK,
        ).grid(row=2, column=0)
        ctk.CTkLabel(
            body, text=EMPTY_CAPTION, anchor="center", justify="center",
            font=self.fonts.font(FS_ROW, cjk=True), text_color=Palette.MUTED,
        ).grid(row=3, column=0, pady=(8, 0))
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

        if self._grid_mode:
            columns = self._columns
            rows = (len(sections) + columns - 1) // columns
            for index, (category, entries) in enumerate(sections):
                row, col = divmod(index, columns)
                card = self._make_card(self, category, entries, fixed_height=False)
                if columns == 2 and index == len(sections) - 1 and col == 0:
                    card.grid(row=row, column=0, columnspan=2, sticky="nsew")
                else:
                    card.grid(row=row, column=col, sticky="nsew")
                self.grid_rowconfigure(row, weight=1, uniform="issue-row")
            for col in range(columns):
                self.grid_columnconfigure(col, weight=1, uniform="issue-col")
            self._layout_rows = rows
            return

        self._scroll = ctk.CTkScrollableFrame(
            self, fg_color=Palette.PAGE, corner_radius=0,
            scrollbar_button_color=Palette.HAIRLINE_STRONG,
            scrollbar_button_hover_color=Palette.MUTED,
        )
        self._scroll.grid(row=0, column=0, sticky="nsew")
        for col in range(self._columns):
            self._scroll.grid_columnconfigure(col, weight=1, uniform="issue-scroll-col")
        for index, (category, entries) in enumerate(sections):
            row, col = divmod(index, self._columns)
            card = self._make_card(self._scroll, category, entries, fixed_height=True)
            if self._columns == 2 and index == len(sections) - 1 and col == 0:
                card.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 2))
            else:
                card.grid(row=row, column=col, sticky="ew", pady=(0, 2))
        self.grid_rowconfigure(0, weight=1)
        self._layout_rows = 1

    def _make_card(self, parent, category, entries, fixed_height: bool) -> _IssueCard:
        cjk = category.key in {"duplicate", "supplement", "other"}
        font = self._cjk_font if cjk else self._mono_font
        card = _IssueCard(parent, self.fonts, category, entries, font, fixed_height)
        self._cards[category.key] = card
        return card
