"""Small, composable customtkinter controls used by the TLG workbench."""
from __future__ import annotations

from typing import Callable, Iterable

import customtkinter as ctk

from .theme import (
    Palette, TypeBook, S1, S2, S3, S4, RADIUS_SM, RADIUS_MD, RADIUS_LG,
    flat_button_kwargs,
)


def hairline(master, color=None, height=1):
    return ctk.CTkFrame(
        master,
        height=height,
        fg_color=color or Palette.HAIRLINE,
        corner_radius=0,
        border_width=0,
    )


def eyebrow(master, text: str, fonts: TypeBook, color=None):
    return ctk.CTkLabel(
        master,
        text=text,
        font=fonts.font(10, "bold", mono=True),
        text_color=color or Palette.MUTED,
        anchor="w",
    )


class SectionHeader(ctk.CTkFrame):
    def __init__(self, master, fonts: TypeBook, index: str, title: str, hint: str = ""):
        super().__init__(master, fg_color="transparent", corner_radius=0, width=1, height=24)
        self.grid_columnconfigure(1, weight=1)
        self.index_label = ctk.CTkLabel(
            self, text=index, width=36, anchor="w", height=22,
            font=fonts.font(11, "bold", mono=True), text_color=Palette.SIGNAL,
        )
        self.index_label.grid(row=0, column=0, sticky="w")
        self.title_label = ctk.CTkLabel(
            self, text=title, anchor="w", height=24,
            font=fonts.font(16, "bold", cjk=True), text_color=Palette.INK,
        )
        self.title_label.grid(row=0, column=1, sticky="w")
        if hint:
            self.hint_label = ctk.CTkLabel(
                self, text=hint, anchor="e", height=20,
                font=fonts.font(11), text_color=Palette.MUTED,
            )
            self.hint_label.grid(row=0, column=2, sticky="e")


class TechCard(ctk.CTkFrame):
    """A paper/metal panel raised with three soft offset shadow layers.

    CustomTkinter has no box-shadow, so the depth is built from behind-layers
    that recede by two pixels each. The light comes from the upper-left; the
    surface stays clean and readable.
    """

    def __init__(self, master, fonts: TypeBook, corner_text: str = "", padding=18):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.shadow_3 = ctk.CTkFrame(
            self, fg_color=Palette.SHADOW_3, corner_radius=RADIUS_LG + 1,
            border_width=0, width=1, height=1,
        )
        self.shadow_3.grid(row=0, column=0, sticky="nsew")
        self.shadow_2 = ctk.CTkFrame(
            self, fg_color=Palette.SHADOW_2, corner_radius=RADIUS_LG,
            border_width=0, width=1, height=1,
        )
        self.shadow_2.grid(row=0, column=0, sticky="nsew", padx=(0, 2), pady=(0, 2))
        self.shadow_1 = ctk.CTkFrame(
            self, fg_color=Palette.SHADOW_1, corner_radius=RADIUS_LG,
            border_width=0, width=1, height=1,
        )
        self.shadow_1.grid(row=0, column=0, sticky="nsew", padx=(0, 4), pady=(0, 4))

        self.surface = ctk.CTkFrame(
            self, fg_color=Palette.SURFACE, border_color=Palette.HAIRLINE,
            border_width=1, corner_radius=RADIUS_LG,
        )
        self.surface.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))
        self.surface.grid_columnconfigure(0, weight=1)
        self.surface.grid_rowconfigure(0, weight=1)
        try:
            self.shadow_3.lower(self.surface)
            self.shadow_2.lower(self.surface)
            self.shadow_1.lower(self.surface)
            self.surface.lift()
        except Exception:
            pass

        self.highlight = ctk.CTkFrame(
            self.surface, height=1, fg_color=Palette.HIGHLIGHT, corner_radius=0,
        )
        self.highlight.place(relx=0, rely=0, relwidth=1.0)
        self.bottom_edge = ctk.CTkFrame(
            self.surface, height=1, fg_color=Palette.SHADOW_1, corner_radius=0,
        )
        self.bottom_edge.place(relx=0, rely=1.0, y=-1, relwidth=1.0)

        self.inner = ctk.CTkFrame(self.surface, fg_color=Palette.SURFACE, corner_radius=0)
        self.inner.grid(row=0, column=0, sticky="nsew", padx=padding, pady=padding)
        self.inner.grid_columnconfigure(0, weight=1)
        if corner_text:
            ctk.CTkLabel(
                self.surface,
                text=corner_text,
                font=fonts.font(9, "normal", mono=True),
                text_color=Palette.MUTED_LIGHT,
                anchor="e",
            ).place(relx=1.0, x=-12, y=8, anchor="ne")


class MetricCard(ctk.CTkFrame):
    def __init__(self, master, fonts: TypeBook, label: str, sublabel: str, accent: str):
        super().__init__(
            master,
            fg_color=Palette.SURFACE,
            border_color=Palette.HAIRLINE,
            border_width=1,
            corner_radius=RADIUS_MD,
            height=104, width=1,
        )
        self.fonts = fonts
        self.value = 0
        self._target = 0
        self._anim_token = 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self.grid_propagate(False)

        ctk.CTkLabel(
            self, text=label, anchor="w", height=15,
            font=fonts.font(9, "bold", mono=True), text_color=Palette.MUTED,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(9, 0))
        self.value_label = ctk.CTkLabel(
            self, text="0", anchor="w", height=34,
            font=fonts.font(28, "bold", mono=True), text_color=Palette.INK,
        )
        self.value_label.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 0))
        ctk.CTkLabel(
            self, text=sublabel, anchor="w", height=16,
            font=fonts.font(10), text_color=Palette.MUTED,
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(0, 7))
        self.accent_line = ctk.CTkFrame(self, height=2, fg_color=accent, corner_radius=0)
        self.accent_line.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 9))

    def set_value(self, target: int):
        target = max(0, int(target))
        if target == self._target:
            return
        self._target = target
        self._anim_token += 1
        token = self._anim_token
        start = self.value
        steps = 16

        def tick(i=0):
            if token != self._anim_token:
                return
            t = min(1.0, i / steps)
            eased = 1 - (1 - t) ** 3
            self.value = int(round(start + (target - start) * eased))
            self.value_label.configure(text=f"{self.value:,}")
            if i < steps:
                self.after(16, lambda: tick(i + 1))
            else:
                self.value = target

        tick()


class StepRail(ctk.CTkFrame):
    def __init__(self, master, fonts: TypeBook):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self.steps = []
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=0)
        self.grid_columnconfigure(2, weight=0)
        for i, (num, text) in enumerate((("01", "目标"), ("02", "内容"), ("03", "运行"))):
            cell = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
            cell.grid(row=0, column=i * 2, sticky="w")
            dot = ctk.CTkLabel(
                cell, text="●", font=fonts.font(12), text_color=Palette.HAIRLINE_STRONG,
                width=16, height=18,
            )
            dot.grid(row=0, column=0)
            num_label = ctk.CTkLabel(
                cell, text=num, font=fonts.font(9, "bold", mono=True),
                text_color=Palette.MUTED_LIGHT, height=18,
            )
            num_label.grid(row=0, column=1, padx=(2, 4))
            text_label = ctk.CTkLabel(
                cell, text=text, font=fonts.font(11, "bold", cjk=True),
                text_color=Palette.MUTED, height=18,
            )
            text_label.grid(row=0, column=2)
            self.steps.append((dot, num_label, text_label))
            if i < 2:
                line = ctk.CTkFrame(self, width=28, height=1, fg_color=Palette.HAIRLINE, corner_radius=0)
                line.grid(row=0, column=i * 2 + 1, padx=10)
        self.set_active(0)

    def set_active(self, index: int):
        for i, (dot, num, text) in enumerate(self.steps):
            if i < index:
                dot.configure(text_color=Palette.SUCCESS)
                num.configure(text_color=Palette.MUTED)
                text.configure(text_color=Palette.INK_SOFT)
            elif i == index:
                dot.configure(text_color=Palette.SIGNAL)
                num.configure(text_color=Palette.SIGNAL)
                text.configure(text_color=Palette.INK)
            else:
                dot.configure(text_color=Palette.HAIRLINE_STRONG)
                num.configure(text_color=Palette.MUTED_LIGHT)
                text.configure(text_color=Palette.MUTED)


class CollapsiblePanel(ctk.CTkFrame):
    """A quiet drawer that expands with an ease-out height animation."""

    def __init__(self, master, fonts: TypeBook, title: str, content_height: int = 190):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self.content_height = content_height
        self.is_open = False
        self._anim_token = 0
        self._title = title
        self.grid_columnconfigure(0, weight=1)

        self.header = ctk.CTkButton(
            self,
            text=f"＋  {title}",
            anchor="w",
            height=38,
            font=fonts.font(12, "bold"),
            command=self.toggle,
            **flat_button_kwargs("ghost"),
        )
        self.header.grid(row=0, column=0, sticky="ew")

        self.content = ctk.CTkFrame(
            self, fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_MD,
            border_width=1, border_color=Palette.HAIRLINE, height=1,
        )
        self.content.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.content.grid_propagate(False)
        self.content.grid_remove()

    def toggle(self):
        if self.is_open:
            self.collapse()
        else:
            self.expand()

    def expand(self):
        if self.is_open:
            return
        self.is_open = True
        self.header.configure(text=f"－  {self._title}")
        self.content.grid()
        self.content.configure(height=1)
        self._anim_token += 1
        token = self._anim_token

        def tick(i=0):
            if token != self._anim_token:
                return
            t = min(1.0, i / 12)
            eased = 1 - (1 - t) ** 3
            self.content.configure(height=max(1, int(self.content_height * eased)))
            if i < 12:
                self.after(14, lambda: tick(i + 1))

        tick()

    def collapse(self):
        if not self.is_open:
            return
        self.is_open = False
        self.header.configure(text=f"＋  {self._title}")
        self._anim_token += 1
        token = self._anim_token
        start = max(1, self.content.winfo_height())

        def tick(i=0):
            if token != self._anim_token:
                return
            t = min(1.0, i / 10)
            eased = 1 - (1 - t) ** 3
            self.content.configure(height=max(1, int(start * (1 - eased))))
            if i < 10:
                self.after(14, lambda: tick(i + 1))
            else:
                self.content.grid_remove()

        tick()


class SlideDrawer(ctk.CTkFrame):
    """A floating right-edge panel; content is supplied by the caller."""

    def __init__(self, master, fonts: TypeBook, width: int = 430, title: str = "SYSTEM"):
        super().__init__(
            master,
            width=width,
            fg_color=Palette.SURFACE,
            border_color=Palette.HAIRLINE_STRONG,
            border_width=1,
            corner_radius=0,
        )
        self.fonts = fonts
        self.panel_width = width
        self.is_open = False
        self._anim_token = 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self, fg_color=Palette.SURFACE_ALT, height=48, corner_radius=0,
                           border_width=0)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            top, text="PULSES LOOM / " + title, font=fonts.font(10, "bold", mono=True),
            text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w", padx=16, pady=14)
        self.close_button = ctk.CTkButton(
            top, text="×", width=40, height=32, font=fonts.font(18),
            fg_color="transparent", hover_color=Palette.SURFACE_SUNKEN,
            text_color=Palette.INK, command=self.close,
        )
        self.close_button.grid(row=0, column=2, sticky="e", padx=8, pady=8)

        ctk.CTkFrame(self, height=1, fg_color=Palette.HAIRLINE, corner_radius=0).grid(
            row=1, column=0, sticky="ew"
        )
        self.body = ctk.CTkFrame(self, fg_color=Palette.SURFACE, corner_radius=0)
        self.body.grid(row=2, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(1, weight=1)
        self.inner_edge = ctk.CTkFrame(
            self, width=4, fg_color=Palette.SHADOW_1, corner_radius=0,
        )
        self.inner_edge.place(x=0, y=0, relheight=1.0)

        self.place(relx=1.0, x=width, y=0, relheight=1.0, anchor="ne")
        self.lift()

    def open(self):
        if self.is_open:
            return
        self.is_open = True
        self.lift()
        self._anim_token += 1
        token = self._anim_token
        start = self.panel_width

        def tick(i=0):
            if token != self._anim_token:
                return
            t = min(1.0, i / 14)
            eased = 1 - (1 - t) ** 3
            x = int(start * (1 - eased))
            self.place_configure(x=x)
            if i < 14:
                self.after(14, lambda: tick(i + 1))

        tick()

    def close(self):
        if not self.is_open:
            return
        self.is_open = False
        self._anim_token += 1
        token = self._anim_token

        def tick(i=0):
            if token != self._anim_token:
                return
            t = min(1.0, i / 12)
            eased = 1 - (1 - t) ** 3
            self.place_configure(x=int(self.panel_width * eased))
            if i < 12:
                self.after(14, lambda: tick(i + 1))

        tick()


class Toast(ctk.CTkFrame):
    """Non-blocking, short-lived feedback that slides in from the top right."""

    def __init__(self, master, fonts: TypeBook):
        super().__init__(
            master,
            width=330,
            height=58,
            fg_color=Palette.SURFACE,
            border_color=Palette.HAIRLINE_STRONG,
            border_width=1,
            corner_radius=RADIUS_MD,
        )
        self.fonts = fonts
        self._hide_token = 0
        self._anim_token = 0
        self.grid_propagate(False)
        self.grid_columnconfigure(1, weight=1)
        self.bar = ctk.CTkFrame(self, width=3, height=1, fg_color=Palette.SIGNAL, corner_radius=0)
        self.bar.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        self.text = ctk.CTkLabel(
            self, text="", anchor="w", justify="left",
            width=250, height=36, fg_color=Palette.SURFACE,
            font=fonts.font(11), text_color=Palette.INK,
        )
        self.text.grid(row=0, column=1, sticky="ew", pady=10)
        self.kind = ctk.CTkLabel(
            self, text="", anchor="e", width=42, height=20,
            fg_color=Palette.SURFACE,
            font=fonts.font(9, "bold", mono=True), text_color=Palette.MUTED,
        )
        self.kind.grid(row=0, column=2, sticky="e", padx=12)
        self.place_forget()

    def show(self, message: str, kind: str = "INFO", duration: int = 2600):
        colours = {
            "INFO": (Palette.INK, "INFO"),
            "SUCCESS": (Palette.SUCCESS, "OK"),
            "ERROR": (Palette.DANGER, "ERR"),
            "WARNING": (Palette.WARNING, "WARN"),
        }
        colour, label = colours.get(kind, colours["INFO"])
        self.bar.configure(fg_color=colour)
        self.text.configure(text=message)
        self.kind.configure(text=label, text_color=colour)
        self._hide_token += 1
        token = self._hide_token
        self._anim_token += 1
        anim = self._anim_token
        host_height = self.master.winfo_height() or 760
        self.place(relx=1.0, x=360, y=max(18, host_height - 148), anchor="ne")
        self.lift()

        def tick(i=0):
            if anim != self._anim_token:
                return
            t = min(1.0, i / 12)
            eased = 1 - (1 - t) ** 3
            self.place_configure(x=int(360 * (1 - eased) - 20))
            if i < 12:
                self.after(14, lambda: tick(i + 1))

        tick()
        self.after(duration, lambda: self.hide(token))

    def hide(self, token):
        if token != self._hide_token:
            return
        self._anim_token += 1
        anim = self._anim_token
        start = self.winfo_x() if self.winfo_exists() else -20

        def tick(i=0):
            if anim != self._anim_token:
                return
            t = min(1.0, i / 10)
            eased = 1 - (1 - t) ** 3
            self.place_configure(x=int(start + (380 - start) * eased))
            if i < 10:
                self.after(14, lambda: tick(i + 1))
            else:
                self.place_forget()

        tick()


class ToggleRow(ctk.CTkFrame):
    """A labelled switch with a short explanation; the whole row is the target."""

    def __init__(self, master, fonts: TypeBook, title: str, detail: str,
                 variable, command: Callable | None = None):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.grid_columnconfigure(0, weight=1)
        self.title = ctk.CTkLabel(
            self, text=title, anchor="w", font=fonts.font(12, "bold"),
            text_color=Palette.INK,
        )
        self.title.grid(row=0, column=0, sticky="w")
        self.detail = ctk.CTkLabel(
            self, text=detail, anchor="w", justify="left", wraplength=300,
            font=fonts.font(10), text_color=Palette.MUTED,
        )
        self.detail.grid(row=1, column=0, sticky="w", pady=(1, 0))
        self.switch = ctk.CTkSwitch(
            self, text="", width=44, height=24,
            switch_width=38, switch_height=20,
            variable=variable, command=command,
            fg_color=Palette.HAIRLINE_STRONG,
            progress_color=Palette.INK,
            button_color=Palette.SURFACE,
            button_hover_color=Palette.SURFACE,
            border_width=1,
            border_color=Palette.HAIRLINE_STRONG,
        )
        self.switch.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))
        self.state_label = ctk.CTkLabel(
            self, text="开", width=20, height=18, anchor="w",
            font=fonts.font(9, "bold", mono=True), text_color=Palette.SUCCESS,
        )
        self.state_label.grid(row=0, column=2, rowspan=2, sticky="e", padx=(5, 0))
        self._variable = variable
        try:
            variable.trace_add("write", lambda *_: self._update_state())
        except Exception:
            pass
        self._update_state()

    def _update_state(self):
        enabled = bool(self._variable.get())
        try:
            self.state_label.configure(
                text="开" if enabled else "关",
                text_color=Palette.SUCCESS if enabled else Palette.MUTED,
            )
        except Exception:
            pass


class ChoiceDialog(ctk.CTkToplevel):
    """A small modal with explicit, human-readable choices.

    Returns True/False/None via ``result`` after ``wait_window``.
    """

    def __init__(self, master, fonts: TypeBook, title: str, message: str,
                 yes: str = "继续", no: str = "取消", cancel: str | None = None,
                 danger: bool = False, width: int = 480):
        super().__init__(master, fg_color=Palette.SURFACE)
        self.result = None
        self.fonts = fonts
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.configure(fg_color=Palette.SURFACE)
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, fg_color=Palette.SURFACE_ALT, height=44, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="PULSES LOOM / DECISION", anchor="w",
            font=fonts.font(9, "bold", mono=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w", padx=16, pady=13)
        ctk.CTkLabel(
            header, text=title.upper(), anchor="e",
            font=fonts.font(9, "normal", mono=True), text_color=Palette.MUTED,
        ).grid(row=0, column=1, sticky="e", padx=16)

        body = ctk.CTkFrame(self, fg_color=Palette.SURFACE, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew", padx=24, pady=(20, 12))
        body.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            body, text=message, anchor="w", justify="left", wraplength=width - 64,
            font=fonts.font(12), text_color=Palette.INK_SOFT,
        ).grid(row=0, column=0, sticky="w")

        actions = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        actions.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 20))
        actions.grid_columnconfigure(0, weight=1)
        if cancel is not None:
            ctk.CTkButton(
                actions, text=cancel, width=92, height=38,
                command=lambda: self._finish(None),
                **flat_button_kwargs("secondary"),
            ).grid(row=0, column=1, padx=(0, 8))
        ctk.CTkButton(
            actions, text=no, width=92, height=38,
            command=lambda: self._finish(False),
            **flat_button_kwargs("secondary"),
        ).grid(row=0, column=2, padx=(0, 8))
        ctk.CTkButton(
            actions, text=yes, width=112, height=38,
            command=lambda: self._finish(True),
            **flat_button_kwargs("danger" if danger else "primary"),
        ).grid(row=0, column=3)

        self.update_idletasks()
        self._center(master, width)
        self.protocol("WM_DELETE_WINDOW", lambda: self._finish(None))
        self.bind("<Escape>", lambda _e: self._finish(None))
        self.after(30, self.lift)

    def _center(self, master, width):
        try:
            x = master.winfo_rootx() + max(0, (master.winfo_width() - width) // 2)
            y = master.winfo_rooty() + max(0, (master.winfo_height() - 220) // 2)
            self.geometry(f"{width}x220+{x}+{y}")
        except Exception:
            self.geometry(f"{width}x220")

    def _finish(self, value):
        self.result = value
        self.grab_release()
        self.destroy()


class RaisedButton(ctk.CTkFrame):
    """A tactile primary button with a layered base and a 1px press travel."""

    def __init__(self, master, fonts: TypeBook, text: str, command,
                 width: int = 212, height: int = 52, font_size: int = 14,
                 kind: str = "signal"):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.grid_columnconfigure(0, weight=1)

        self.base_3 = ctk.CTkFrame(self, fg_color=Palette.SHADOW_3, corner_radius=RADIUS_SM + 2, width=width, height=height)
        self.base_3.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        self.base_2 = ctk.CTkFrame(self, fg_color=Palette.SHADOW_2, corner_radius=RADIUS_SM + 1, width=width, height=height)
        self.base_2.grid(row=0, column=0, sticky="ew", pady=(0, 3))
        self.base_1 = ctk.CTkFrame(self, fg_color=Palette.SHADOW_1, corner_radius=RADIUS_SM, width=width, height=height)
        self.base_1.grid(row=0, column=0, sticky="ew", pady=(0, 1))

        button_kwargs = flat_button_kwargs(kind)
        button_kwargs.setdefault("text_color_disabled", Palette.MUTED)
        self.button = ctk.CTkButton(
            self, text=text, width=width, height=height,
            font=fonts.font(font_size, "bold", cjk=True), command=command,
            **button_kwargs,
        )
        self.button.grid(row=0, column=0, sticky="ew")
        for base in (self.base_3, self.base_2, self.base_1):
            try:
                base.lower(self.button)
            except Exception:
                pass
        try:
            self.button.lift()
        except Exception:
            pass
        self.button.bind("<ButtonPress-1>", self._press, add="+")
        self.button.bind("<ButtonRelease-1>", self._release, add="+")

    def _press(self, _event=None):
        try:
            self.button.grid_configure(pady=(2, 0))
            self.base_1.grid_configure(pady=(0, 3))
        except Exception:
            pass

    def _release(self, _event=None):
        try:
            self.button.grid_configure(pady=(0, 0))
            self.base_1.grid_configure(pady=(0, 1))
        except Exception:
            pass

    def configure(self, **kwargs):
        return self.button.configure(**kwargs)

    def cget(self, key):
        if key == "fg_color":
            return "transparent"
        if hasattr(self, "button"):
            return self.button.cget(key)
        return super().cget(key)
