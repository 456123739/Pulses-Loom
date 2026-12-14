"""Decision dialog for duplicate gun packs.

One modal, one row per duplicate copy, three explicit choices.  Batch controls
sit at the top, a live summary at the bottom says exactly what will happen.
The dialog returns ``{absolute_copy_path: keep|ignore|delete}``; it never
touches the filesystem itself, so the decision is safe to unit-test and the
service can re-check the situation before acting.
"""
from __future__ import annotations

import os
from typing import Callable

import customtkinter as ctk

from .components import Segmented, attach_focus_ring, hairline
from .theme import (
    Palette,
    TypeBook,
    RADIUS_SM,
    FS_BODY,
    FS_MICRO,
    FS_ROW,
    FS_TITLE,
    flat_button_kwargs,
)

# (internal decision, label shown to the user)
DECISIONS = (
    ("keep", "不是重复"),
    ("ignore", "忽略"),
    ("delete", "删除"),
)
LABEL_FOR = {key: label for key, label in DECISIONS}
DECISION_FOR_LABEL = {label: key for key, label in DECISIONS}


class DuplicateDialog(ctk.CTkToplevel):
    """Modal list of duplicate copies with per-row decisions."""

    def __init__(self, master, fonts: TypeBook, duplicate_info, on_reveal: Callable[[str], None] | None = None,
                 width: int = 860):
        # CTkToplevel.__init__ processes events on Windows while changing the
        # titlebar colour.  A callback can therefore see this window before
        # construction has finished; the marker lets callers wait for a fully
        # built dialog instead of a half-initialised Toplevel.
        self._ready = False
        self.result: dict[str, str] | None = None
        self._rows: list[tuple[str, ctk.StringVar]] = []
        self._groups = 0
        self._copies = 0
        super().__init__(master, fg_color=Palette.SURFACE)
        self.fonts = fonts
        self._on_reveal = on_reveal

        self.title("重复枪包")
        self.resizable(False, False)
        self.transient(master)
        self.configure(fg_color=Palette.SURFACE)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ------------------------------------------------------------ header
        header = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 10))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="发现重复枪包", anchor="w", height=28,
            font=fonts.font(FS_TITLE, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        self.caption = ctk.CTkLabel(
            header, text="", anchor="w", justify="left", wraplength=width - 56,
            font=fonts.font(FS_BODY, cjk=True), text_color=Palette.INK_SOFT,
        )
        self.caption.grid(row=1, column=0, sticky="w", pady=(6, 0))

        batch = ctk.CTkFrame(header, fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_SM)
        batch.grid(row=2, column=0, sticky="ew", pady=(14, 0))
        batch.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            batch, text="统一处理", anchor="w", height=20,
            font=fonts.font(FS_MICRO, "bold", cjk=True), text_color=Palette.MUTED,
        ).grid(row=0, column=0, sticky="w", padx=(14, 0))
        button_specs = (
            ("全部不是重复", "keep", "secondary"),
            ("全部忽略", "ignore", "secondary"),
            ("全部删除", "delete", "danger"),
        )
        for offset, (text, value, kind) in enumerate(button_specs):
            button = ctk.CTkButton(
                batch, text=text, width=112, height=30,
                font=fonts.font(FS_MICRO, cjk=True),
                command=lambda v=value: self._set_all(v),
                **flat_button_kwargs(kind),
            )
            attach_focus_ring(button)
            button.grid(row=0, column=offset + 1, padx=(0, 8 if offset < 2 else 14), pady=8)

        # ------------------------------------------------------------ listing
        self.scroll = ctk.CTkScrollableFrame(
            self, fg_color=Palette.SURFACE, corner_radius=0,
            scrollbar_button_color=Palette.HAIRLINE_STRONG,
            scrollbar_button_hover_color=Palette.MUTED,
        )
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=(20, 14), pady=(0, 6))
        self.scroll.grid_columnconfigure(0, weight=1)
        self._build_rows(duplicate_info)

        # ------------------------------------------------------------- footer
        footer = ctk.CTkFrame(self, fg_color=Palette.SURFACE, corner_radius=0)
        footer.grid(row=2, column=0, sticky="ew", padx=28, pady=(6, 20))
        footer.grid_columnconfigure(0, weight=1)
        self.summary = ctk.CTkLabel(
            footer, text="", anchor="w", justify="left",
            font=fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
        )
        self.summary.grid(row=0, column=0, sticky="w", pady=(0, 10))
        ctk.CTkButton(
            footer, text="取消", width=86, height=38,
            font=fonts.font(FS_BODY, cjk=True),
            command=lambda: self._finish(None), **flat_button_kwargs("ghost"),
        ).grid(row=1, column=1, padx=(0, 6))
        self.confirm_button = ctk.CTkButton(
            footer, text="继续处理", width=116, height=38,
            font=fonts.font(FS_BODY, "bold", cjk=True),
            command=self._apply, **flat_button_kwargs("signal"),
        )
        attach_focus_ring(self.confirm_button)
        self.confirm_button.grid(row=1, column=2)

        self._refresh_summary()
        self.protocol("WM_DELETE_WINDOW", lambda: self._finish(None))
        self.bind("<Escape>", lambda _event: self._finish(None))

        height = min(640, max(420, 250 + min(self._copies, 6) * 62))
        try:
            self.update_idletasks()
            parent_x = master.winfo_rootx()
            parent_y = master.winfo_rooty()
            x = parent_x + max(0, (master.winfo_width() - width) // 2)
            y = parent_y + max(0, (master.winfo_height() - height) // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            self.geometry(f"{width}x{height}")
        self.after(30, self.lift)
        try:
            self.grab_set()
        except Exception:
            pass
        self._ready = True

    # -------------------------------------------------------------- content
    def _build_rows(self, duplicate_info):
        for namespace in sorted(duplicate_info):
            for main, copies in duplicate_info[namespace]:
                self._groups += 1
                group = ctk.CTkFrame(self.scroll, fg_color="transparent", corner_radius=0)
                group.grid(row=self._groups - 1, column=0, sticky="ew", pady=(6, 4))
                group.grid_columnconfigure(0, weight=1)
                local = 0

                head = ctk.CTkFrame(group, fg_color="transparent", corner_radius=0)
                head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
                head.grid_columnconfigure(1, weight=1)
                ctk.CTkLabel(
                    head, text=f"命名空间  {namespace}", anchor="w", height=20,
                    font=self.fonts.font(FS_ROW, "bold", cjk=True), text_color=Palette.INK_SOFT,
                ).grid(row=0, column=0, sticky="w")
                ctk.CTkLabel(
                    head, text=f"原包（保留）  {os.path.basename(main)}", anchor="w",
                    height=20, font=self.fonts.font(FS_ROW, cjk=True), text_color=Palette.MUTED,
                ).grid(row=0, column=1, sticky="w", padx=(16, 0))

                for copy in sorted(copies):
                    self._copies += 1
                    local += 1
                    row = ctk.CTkFrame(group, fg_color=Palette.SURFACE_SOFT, corner_radius=RADIUS_SM)
                    row.grid(row=local, column=0, sticky="ew", pady=(0, 5))
                    row.grid_columnconfigure(0, weight=1)

                    ctk.CTkLabel(
                        row, text=os.path.basename(copy), anchor="w", justify="left",
                        wraplength=360, height=20,
                        font=self.fonts.font(FS_BODY, cjk=True), text_color=Palette.INK,
                    ).grid(row=0, column=0, sticky="w", padx=(14, 8), pady=8)

                    locate = ctk.CTkButton(
                        row, text="定位", width=52, height=28,
                        font=self.fonts.font(FS_MICRO, cjk=True),
                        command=lambda path=copy: self._reveal(path),
                        **flat_button_kwargs("ghost"),
                    )
                    attach_focus_ring(locate)
                    locate.grid(row=0, column=1, sticky="e", padx=(0, 4))

                    variable = ctk.StringVar(value=LABEL_FOR["ignore"])
                    selector = Segmented(
                        row, self.fonts, [label for _key, label in DECISIONS], variable,
                        chip_width=72,
                        tones={
                            LABEL_FOR["keep"]: (Palette.SUCCESS_SOFT, Palette.SUCCESS, Palette.SUCCESS),
                            LABEL_FOR["delete"]: (Palette.DANGER_SOFT, Palette.DANGER, Palette.DANGER),
                        },
                    )
                    selector.grid(row=0, column=2, sticky="e", padx=(0, 10), pady=7)
                    variable.trace_add("write", lambda *_args: self._refresh_summary())
                    self._rows.append((copy, variable))

                hairline(group).grid(row=local + 1, column=0, sticky="ew", pady=(4, 2))

        self.caption.configure(
            text=(
                f"{self._groups} 组重复，共 {self._copies} 个副本与已有枪包逐文件相同。\n"
                "不是重复＝按正常枪包并入战利品表；忽略＝不改文件、本次不处理；"
                "删除＝先移入回收站再继续。忽略的副本下次仍会被检测到。"
            )
        )

    # --------------------------------------------------------------- actions
    def _reveal(self, path: str):
        if self._on_reveal:
            try:
                self._on_reveal(path)
            except Exception:
                pass

    def _set_all(self, decision: str):
        label = LABEL_FOR.get(decision)
        if not label:
            return
        for _path, variable in self._rows:
            variable.set(label)
        self._refresh_summary()

    def _decision_counts(self) -> dict[str, int]:
        counts = {key: 0 for key, _label in DECISIONS}
        for _path, variable in self._rows:
            key = DECISION_FOR_LABEL.get(variable.get(), "ignore")
            counts[key] = counts.get(key, 0) + 1
        return counts

    def _refresh_summary(self):
        counts = self._decision_counts()
        parts = []
        if counts["keep"]:
            parts.append(f"并入表 {counts['keep']}")
        if counts["ignore"]:
            parts.append(f"忽略 {counts['ignore']}")
        if counts["delete"]:
            parts.append(f"移入回收站 {counts['delete']}")
        text = "本次将：" + ("、".join(parts) if parts else "未选择")
        colour = Palette.DANGER if counts["delete"] else Palette.MUTED
        try:
            self.summary.configure(text=text, text_color=colour)
        except Exception:
            pass

    def _apply(self):
        self._finish({
            path: DECISION_FOR_LABEL.get(variable.get(), "ignore")
            for path, variable in self._rows
        })

    def _finish(self, value):
        self.result = value
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
