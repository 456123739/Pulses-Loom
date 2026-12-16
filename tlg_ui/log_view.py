"""Read-only, themed log surface for the 运行日志 page.

The console used to be a CTkTextbox inside a drawer with a single font.  This
view keeps timestamps quiet, lets the message carry its level colour, and
auto-hides the scrollbar when the text fits.  It is still a normal Tk Text, so
copying and keyboard scrolling keep working.
"""
from __future__ import annotations

import re
import tkinter as tk
import tkinter.font as tkfont

import customtkinter as ctk

from .theme import (
    Palette,
    TypeBook,
    RADIUS_MD,
    FS_ROW,
    FS_MICRO,
    FS_HERO,
)

TIMESTAMP = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\]\s?(.*)", re.S)
RULE = re.compile(r"^[-=_]{3,}$")
LEVELS = ("INFO", "SUCCESS", "WARNING", "ERROR")


class LogView(ctk.CTkFrame):
    """A rounded console well with a read-only text widget."""

    def __init__(self, master, fonts: TypeBook, follow_variable=None):
        super().__init__(master, fg_color=Palette.CONSOLE, corner_radius=RADIUS_MD)
        self.fonts = fonts
        self.follow_variable = follow_variable
        self.entry_count = 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        scale = self._get_widget_scaling()
        root = self.winfo_toplevel()
        body_size = -max(10, round(FS_ROW * scale))
        time_size = -max(9, round(FS_MICRO * scale))
        self._body_font = tkfont.Font(root=root, family=fonts.mono, size=body_size)
        self._time_font = tkfont.Font(root=root, family=fonts.mono, size=time_size)
        self._bold_font = tkfont.Font(root=root, family=fonts.mono, size=body_size, weight="bold")

        self.text_widget = tk.Text(
            self, wrap="word", height=1, width=1,
            bg=Palette.CONSOLE, fg=Palette.CONSOLE_TEXT,
            bd=0, relief="flat", highlightthickness=0,
            padx=20, pady=16, cursor="xterm",
            insertbackground=Palette.CONSOLE_TEXT,
            selectbackground=Palette.SIGNAL_SOFT, selectforeground=Palette.INK,
        )
        self.text_widget.grid(row=0, column=0, sticky="nsew")
        self.vbar = ctk.CTkScrollbar(
            self, width=8, orientation="vertical", command=self.text_widget.yview,
            fg_color=Palette.CONSOLE, button_color=Palette.CONSOLE_LINE,
            button_hover_color=Palette.MUTED_LIGHT, corner_radius=4, border_spacing=0,
        )
        self.vbar.grid(row=0, column=1, sticky="ns", padx=(0, 6), pady=10)
        self.text_widget.configure(yscrollcommand=self.vbar.set)
        self.text_widget.tag_config("log_body", font=self._body_font, spacing1=3, spacing3=3)
        self.text_widget.tag_config("ts", foreground=Palette.CONSOLE_MUTED, font=self._time_font)
        self.text_widget.tag_config("INFO", foreground=Palette.CONSOLE_TEXT)
        self.text_widget.tag_config("SUCCESS", foreground=Palette.SUCCESS)
        self.text_widget.tag_config("WARNING", foreground=Palette.WARNING)
        self.text_widget.tag_config("ERROR", foreground=Palette.DANGER)
        self.text_widget.tag_config("rule", foreground=Palette.CONSOLE_MUTED)
        self.text_widget.tag_config("strong", font=self._bold_font)
        self.text_widget.configure(state="disabled")

        self.empty = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.empty.place(relx=0.5, rely=0.46, anchor="center")
        accent = ctk.CTkFrame(self.empty, width=30, height=3, corner_radius=2, fg_color=Palette.ACTION)
        accent.grid(row=0, column=0, pady=(0, 16))
        accent.grid_propagate(False)
        ctk.CTkLabel(
            self.empty, text="还没有日志", anchor="center", height=42,
            font=fonts.font(FS_HERO, "normal", display=True), text_color=Palette.INK_SOFT,
        ).grid(row=1, column=0)
        ctk.CTkLabel(
            self.empty, text="点击「开始生成」后，这里会实时记录处理过程。",
            anchor="center", font=fonts.font(FS_ROW, cjk=True), text_color=Palette.CONSOLE_MUTED,
        ).grid(row=2, column=0, pady=(6, 0))
        self.empty.lift()

    # ------------------------------------------------------------------ data
    def _follow(self) -> bool:
        try:
            return True if self.follow_variable is None else bool(self.follow_variable.get())
        except Exception:
            return True

    def append(self, message: str, level: str = "INFO"):
        level = str(level) if str(level) in LEVELS else "INFO"
        message = str(message)
        match = TIMESTAMP.match(message)
        if match:
            stamp, body = match.groups()
        else:
            stamp, body = "", message
        try:
            self.text_widget.configure(state="normal")
            if stamp:
                self.text_widget.insert("end", f"{stamp}  ", ("log_body", "ts"))
            tags = ["log_body", level]
            if RULE.fullmatch(body.strip()):
                tags = ["log_body", "rule"]
            elif body.startswith("阶段") or body.startswith("Pulses Loom 生成任务"):
                tags = ["log_body", "strong", level]
            self.text_widget.insert("end", body, tuple(tags))
            self.text_widget.insert("end", "\n", ("log_body",))
            self.text_widget.configure(state="disabled")
            self.entry_count += 1
            if self.empty.winfo_ismapped() or self.entry_count == 1:
                self.empty.place_forget()
            if self._follow():
                self.text_widget.see("end")
        except Exception:
            pass

    def replace(self, entries):
        self.clear()
        for message, level in entries:
            self.append(message, level)

    def clear(self):
        try:
            self.text_widget.configure(state="normal")
            self.text_widget.delete("1.0", "end")
            self.text_widget.configure(state="disabled")
        except Exception:
            pass
        self.entry_count = 0
        try:
            self.empty.place(relx=0.5, rely=0.46, anchor="center")
            self.empty.lift()
        except Exception:
            pass

    def text(self) -> str:
        try:
            return self.text_widget.get("1.0", "end-1c")
        except Exception:
            return ""

    def see_end(self):
        try:
            self.text_widget.see("end")
        except Exception:
            pass
