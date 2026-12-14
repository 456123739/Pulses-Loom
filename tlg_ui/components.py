"""Composable customtkinter controls for the Pulses Loom workbench.

Design rules for this file (learned the hard way — see docs/audit/UI_REDESIGN.md):

* Panels have **no border**. Depth comes from a real two-layer soft shadow plus
  one tonal step, never from a 1px outline or stacked offset frames.
* Two corner radii only: controls 6, panels 10.
* Nothing is smaller than 11px. Monospace is reserved for numerals, paths and
  version strings — never for a product name or a section heading.
* One honest label per control: no bilingual duplication, no "开/关" caption
  next to a switch that already shows its state.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from .shadow import make_shadow_layers
from .theme import (
    Palette, TypeBook, RADIUS_SM, RADIUS_LG, RADIUS_PILL,
    FS_MICRO, FS_BODY, FS_ROW, FS_HEADING, FS_TITLE, FS_DISPLAY,
    flat_button_kwargs,
)


def hairline(master, color=None, height=1, width=0):
    """A divider that actually renders.

    A 1px CTkFrame draws its rounded rectangle at height-1, so a "hairline" made
    from CTk collapses to zero pixels (measured: 0 divider pixels in every
    screenshot). A plain Tk frame paints the single row.
    """
    return tk.Frame(master, height=height, width=width if width else 1,
                    bg=color or Palette.DIVIDER, bd=0, highlightthickness=0)


def _pill_points(x0, y0, x1, y1, radius, steps=8):
    import math as _math
    points = []
    for cx, cy, start, end in (
        (x1 - radius, y0 + radius, -90, 0),
        (x1 - radius, y1 - radius, 0, 90),
        (x0 + radius, y1 - radius, 90, 180),
        (x0 + radius, y0 + radius, 180, 270),
    ):
        for step in range(steps + 1):
            angle = _math.radians(start + (end - start) * step / steps)
            points.extend((cx + radius * _math.cos(angle), cy + radius * _math.sin(angle)))
    return points


def _blend(bottom: str, top: str, alpha: float) -> str:
    from .shadow import _blend as blend
    return blend(bottom, top, alpha)


def focusable(widget, colour: str | None = None):
    """Alias kept short for call sites: make a control reachable and visible."""
    return attach_focus_ring(widget, colour)


def attach_focus_ring(widget, colour: str | None = None):
    """Make keyboard focus visible on a CustomTkinter button.

    The vendored CTkButton has no FocusIn handling at all, so a keyboard-only
    user cannot see where they are. One extra pixel of outline on focus is
    enough and costs no extra widget.
    """
    colour = colour or Palette.FOCUS
    try:
        base_width = int(widget.cget("border_width"))
    except Exception:
        base_width = 0
    # CTk draws buttons on an internal canvas; that canvas is the widget Tk can
    # actually focus (CTkButton itself rejects takefocus).
    target = getattr(widget, "_canvas", widget)
    try:
        target.configure(takefocus=1)
    except Exception:
        pass

    def focus_in(_event=None):
        try:
            widget.configure(border_width=max(1, base_width), border_color=colour)
        except Exception:
            pass

    def focus_out(_event=None):
        try:
            widget.configure(border_width=base_width)
        except Exception:
            pass

    for sequence, handler in (("<FocusIn>", focus_in), ("<FocusOut>", focus_out)):
        for bound in (target, widget):
            try:
                bound.bind(sequence, handler, add="+")
            except Exception:
                pass
    return widget


def set_subtree_focusable(root, enabled: bool):
    """Take an off-screen surface out of (or back into) the Tab order.

    Tk keeps placed-but-off-screen widgets in the focus chain, which is how the
    closed drawers ended up as four tab stops outside the window.
    """
    stack = [root]
    while stack:
        node = stack.pop()
        for target in (node, getattr(node, "_canvas", None), getattr(node, "_entry", None)):
            if target is None:
                continue
            try:
                target.configure(takefocus=1 if enabled else 0)
            except Exception:
                pass
        try:
            stack.extend(node.winfo_children())
        except Exception:
            pass


def focusable_input(widget, colour: str | None = None):
    """CTkEntry / CTkComboBox focus through their internal tk.Entry."""
    colour = colour or Palette.FOCUS
    inner = getattr(widget, "_entry", None) or getattr(widget, "_canvas", None) or widget
    try:
        inner.configure(takefocus=1)
    except Exception:
        pass
    try:
        inner.bind("<FocusIn>", lambda _e: widget.configure(border_width=1, border_color=colour), add="+")
        inner.bind("<FocusOut>", lambda _e: widget.configure(border_width=0), add="+")
    except Exception:
        pass
    return widget


def surface_behind(widget, depth: int = 3) -> str:
    """Walk up until we find a real fill colour (transparent frames are skipped)."""
    node = widget
    for _ in range(depth + 2):
        try:
            colour = node.cget("fg_color")
        except Exception:
            colour = None
        if isinstance(colour, str) and colour not in ("transparent", ""):
            return colour
        node = getattr(node, "master", None)
        if node is None:
            break
    return Palette.SURFACE


class SectionHeader(ctk.CTkFrame):
    """A plain heading with an optional quiet caption and a trailing control."""

    def __init__(self, master, fonts: TypeBook, title: str, caption: str = "", trailing=None):
        super().__init__(master, fg_color="transparent", corner_radius=0, width=1, height=26)
        self.grid_columnconfigure(1, weight=1)
        self.title_label = ctk.CTkLabel(
            self, text=title, anchor="w", height=26,
            font=fonts.font(FS_HEADING, "bold", cjk=True), text_color=Palette.INK,
        )
        self.title_label.grid(row=0, column=0, sticky="w")
        self.caption_label = None
        if caption:
            self.caption_label = ctk.CTkLabel(
                self, text=caption, anchor="w", height=20,
                font=fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
            )
            self.caption_label.grid(row=0, column=1, sticky="w", padx=(12, 0), pady=(5, 0))
        if trailing is not None:
            trailing.grid(row=0, column=2, sticky="e")


class TechCard(ctk.CTkFrame):
    """A borderless panel lifted by a genuine soft shadow."""

    def __init__(self, master, fonts: TypeBook, padding: int = 20, tone: str | None = None,
                 radius: int = RADIUS_LG, inset: int = 14, elevation: float = 1.0):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.fonts = fonts
        self._radius = radius
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.ambient, self.key = make_shadow_layers(
            self, inset=inset, radius=radius,
            ambient=0.085 * elevation, key=0.13 * elevation,
            bg=Palette.BG,
        )

        surface_colour = tone or Palette.SURFACE
        # On a near-black page a shadow alone reads as nothing (measured 1.10:1),
        # so the dark theme gets a 1px hairline as the primary separator.
        dark_page = sum(int(Palette.BG.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) < 200
        # CTk leaves a 1px transparent edge inside every rounded frame; without
        # matching bg_color that edge shows the page colour and reads as a seam
        # between the card and its own shadow. Paint it with the shadow's
        # first-ring colour instead.
        edge_colour = _blend(Palette.BG, Palette.SHADOW_INK, 0.13 * elevation)
        self.surface = ctk.CTkFrame(
            self, fg_color=surface_colour, bg_color=edge_colour, corner_radius=radius,
            border_width=1 if dark_page else 0,
            border_color=Palette.HAIRLINE if dark_page else surface_colour,
        )
        self.surface.grid(row=0, column=0, sticky="nsew", padx=inset, pady=inset)
        self.surface.grid_columnconfigure(0, weight=1)
        self.surface.grid_rowconfigure(0, weight=1)

        self.inner = ctk.CTkFrame(self.surface, fg_color=surface_colour, corner_radius=0)
        self.inner.grid(row=0, column=0, sticky="nsew", padx=padding, pady=padding)
        self.inner.grid_columnconfigure(0, weight=1)


class Segmented(ctk.CTkFrame):
    """A segmented control drawn from three real buttons.

    CTkSegmentedButton cannot colour its selected label independently of the
    track (selected chip fill == label colour => 1.4:1 contrast) and ignores the
    requested width, so the settings rows ended up with an unreadable,
    undersized control. This one is explicit.
    """

    def __init__(self, master, fonts: TypeBook, values, variable, command=None,
                 mono: bool = False, chip_width: int = 74, tones=None):
        # The old code left the frame at CTkFrame's default 200px and clipped
        # the third chip.  Size it from the chips it really contains.
        track_width = 4 + len(values) * chip_width + 4 * max(0, len(values) - 1)
        super().__init__(master, fg_color=Palette.SURFACE_SUNKEN, corner_radius=RADIUS_SM,
                         width=track_width, height=34, border_width=0)
        self.grid_propagate(False)
        self._variable = variable
        self._command = command
        self._buttons = {}
        # Optional per-value selected look: {value: (fill, border, text)}.
        # Used for destructive choices (删除) so the selected state cannot be
        # mistaken for a neutral one.
        self._tones = dict(tones or {})
        track = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        track.pack(fill="both", expand=True, padx=2, pady=2)
        for index, value in enumerate(values):
            button = ctk.CTkButton(
                track, text=value, width=chip_width, height=28,
                font=fonts.font(FS_MICRO, "bold", cjk=not mono, mono=mono),
                fg_color="transparent", hover_color=Palette.DIVIDER,
                text_color=Palette.INK_SOFT, corner_radius=RADIUS_SM - 1,
                border_width=0, command=lambda v=value: self.select(v),
            )
            button.pack(side="left", padx=(0 if index == 0 else 4, 0))
            focusable(button)
            self._buttons[value] = button
        self._paint()
        try:
            variable.trace_add("write", lambda *_: self._paint())
        except Exception:
            pass

    def select(self, value):
        self._variable.set(value)
        self._paint()
        if self._command:
            self._command(value)

    def _paint(self):
        current = self._variable.get()
        for value, button in self._buttons.items():
            active = value == current
            fill, border, text = self._tones.get(value, (
                Palette.SURFACE, Palette.INK, Palette.INK,
            ))
            button.configure(
                fg_color=fill if active else "transparent",
                hover_color=fill if active else Palette.DIVIDER,
                text_color=text if active else Palette.INK_SOFT,
                # a fill swap alone measured 1.23:1 against the track, so the
                # selected chip also carries a 1px outline (non-colour cue)
                border_width=1 if active else 0,
                border_color=border if active else Palette.SURFACE,
            )


class ChoiceDialog(ctk.CTkToplevel):
    """A small modal with explicit, human-readable choices."""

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

        body = ctk.CTkFrame(self, fg_color=Palette.SURFACE, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew", padx=26, pady=(24, 12))
        body.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            body, text=title, anchor="w", height=26,
            font=fonts.font(FS_TITLE, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            body, text=message, anchor="w", justify="left", wraplength=width - 64,
            font=fonts.font(FS_BODY, cjk=True), text_color=Palette.INK_SOFT,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

        actions = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        actions.grid(row=2, column=0, sticky="ew", padx=26, pady=(8, 22))
        actions.grid_columnconfigure(0, weight=1)
        if cancel is not None:
            ctk.CTkButton(
                actions, text=cancel, width=92, height=38,
                font=fonts.font(FS_BODY, cjk=True),
                command=lambda: self._finish(None), **flat_button_kwargs("ghost"),
            ).grid(row=0, column=1, padx=(0, 6))
        if no:
            ctk.CTkButton(
                actions, text=no, width=92, height=38,
                font=fonts.font(FS_BODY, cjk=True),
                command=lambda: self._finish(False), **flat_button_kwargs("secondary"),
            ).grid(row=0, column=2, padx=(0, 8))
        ctk.CTkButton(
            actions, text=yes, width=112, height=38,
            font=fonts.font(FS_BODY, "bold", cjk=True),
            command=lambda: self._finish(True),
            **flat_button_kwargs("danger" if danger else "primary"),
        ).grid(row=0, column=3)

        self.update_idletasks()
        self.configure(fg_color=Palette.SURFACE)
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
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


class RaisedButton(ctk.CTkFrame):
    """Primary action: one soft shadow, a 1px press travel, no stacked bases."""

    def __init__(self, master, fonts: TypeBook, text: str, command,
                 width: int = 212, height: int = 52, font_size: int = FS_ROW,
                 kind: str = "signal"):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.grid_columnconfigure(0, weight=1)

        self._inset = 7
        self._shadow_main, self._shadow_soft = make_shadow_layers(
            self, inset=self._inset, radius=RADIUS_SM,
            ambient=0.03, key=0.09, key_offset=(0, 3),
            bg=surface_behind(master),
        )

        button_kwargs = flat_button_kwargs(kind)
        button_kwargs.setdefault("text_color_disabled", Palette.MUTED)
        button_kwargs.setdefault("corner_radius", RADIUS_SM)
        self.button = ctk.CTkButton(
            self, text=text, width=width, height=height,
            font=fonts.font(font_size, "bold", cjk=True), command=command,
            **button_kwargs,
        )
        self.button.grid(row=0, column=0, sticky="ew", padx=self._inset, pady=(self._inset - 2, self._inset))
        self.button.bind("<ButtonPress-1>", self._press, add="+")
        self.button.bind("<ButtonRelease-1>", self._release, add="+")

    def _press(self, _event=None):
        try:
            self.button.grid_configure(pady=(self._inset, self._inset - 2))
            self._shadow_main.configure_shadow(opacity=0.05, offset=(0, 1))
        except Exception:
            pass

    def _release(self, _event=None):
        try:
            self.button.grid_configure(pady=(self._inset - 2, self._inset))
            self._shadow_main.configure_shadow(opacity=0.07, offset=(0, 3))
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


class SlideDrawer(tk.Frame):
    """A floating right-edge panel with a real shadow and an ease-out slide."""

    def __init__(self, master, fonts: TypeBook, width: int = 430, title: str = "控制台"):
        super().__init__(master, width=width, height=1, bg=Palette.BG,
                         highlightthickness=0, bd=0)
        # Without this the frame shrinks to its children and the panel width
        # silently collapses (the "264px drawer" bug).
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.fonts = fonts
        self.panel_width = width
        self.is_open = False
        self.on_settled = None
        self._animating = False
        self._anim_token = 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._inset = 12
        self.ambient, self.key = make_shadow_layers(
            self, inset=self._inset, radius=0, ambient=0.05, key=0.08,
            key_offset=(0, 1),
        )

        self.panel = ctk.CTkFrame(self, fg_color=Palette.SURFACE, corner_radius=0, border_width=0)
        self.panel.grid(row=0, column=0, sticky="nsew", padx=(12, 0), pady=0)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.panel.grid_columnconfigure(0, weight=1)
        self.panel.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self.panel, fg_color="transparent", corner_radius=0, height=52)
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top, text=title, anchor="w", height=28,
            font=fonts.font(FS_TITLE, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        self.close_button = ctk.CTkButton(
            top, text="×", width=32, height=30, font=fonts.font(FS_TITLE),
            fg_color="transparent", hover_color=Palette.SURFACE_SUNKEN,
            text_color=Palette.MUTED, command=self.close, corner_radius=RADIUS_SM,
        )
        self.close_button.grid(row=0, column=1, sticky="e")

        hairline(self.panel).grid(row=1, column=0, sticky="ew")
        self.body = ctk.CTkFrame(self.panel, fg_color=Palette.SURFACE, corner_radius=0)
        self.body.grid(row=2, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(1, weight=1)

        # CTkFrame rejects width/height in place(); size it through configure()
        # and let place() only position it, otherwise the panel collapses to
        # its content width.
        self.place(relx=1.0, x=width, y=0, relheight=1.0, anchor="ne")

    def open(self):
        if self.is_open:
            return
        self.is_open = True
        self._animating = True
        set_subtree_focusable(self, True)
        self.lift()
        self._anim_token += 1
        token = self._anim_token
        start = self.panel_width

        def tick(i=0):
            if token != self._anim_token:
                return
            eased = 1 - (1 - min(1.0, i / 14)) ** 3
            self.place_configure(x=int(start * (1 - eased)))
            if i < 14:
                self.after(14, lambda: tick(i + 1))
            else:
                self._settle()

        tick()

    @property
    def is_animating(self) -> bool:
        return bool(self._animating)

    def _settle(self):
        self._animating = False
        if not self.is_open:
            set_subtree_focusable(self, False)
        """Let the owner republish state (UI probe, nav highlight, tests)."""
        if callable(getattr(self, "on_settled", None)):
            try:
                self.on_settled()
            except Exception:
                pass

    def close(self):
        if not self.is_open:
            return
        self.is_open = False
        self._animating = True
        self._anim_token += 1
        token = self._anim_token

        def tick(i=0):
            if token != self._anim_token:
                return
            eased = 1 - (1 - min(1.0, i / 12)) ** 3
            self.place_configure(x=int(self.panel_width * eased))
            if i < 12:
                self.after(14, lambda: tick(i + 1))
            else:
                self._settle()

        tick()


class Toast(ctk.CTkFrame):
    """Non-blocking feedback that slides in from the bottom right."""

    WIDTH = 330
    HEIGHT = 58

    def __init__(self, master, fonts: TypeBook):
        super().__init__(master, fg_color="transparent",
                         width=self.WIDTH, height=self.HEIGHT, corner_radius=0)
        self.fonts = fonts
        self._hide_token = 0
        self._anim_token = 0
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._shadow, _ = make_shadow_layers(
            self, inset=8, radius=RADIUS_LG, ambient=0.07, key=0.13, key_offset=(0, 3),
            bg=surface_behind(master),
        )
        self.panel = ctk.CTkFrame(
            self, fg_color=Palette.SURFACE, corner_radius=RADIUS_LG, border_width=0,
        )
        self.panel.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.panel.grid_columnconfigure(1, weight=1)

        self.bar = ctk.CTkFrame(self.panel, width=3, height=self.HEIGHT - 22,
                                fg_color=Palette.SIGNAL, corner_radius=RADIUS_PILL)
        self.bar.grid(row=0, column=0, sticky="ns", padx=(12, 10), pady=11)
        self.text = ctk.CTkLabel(
            self.panel, text="", anchor="w", justify="left", height=34,
            font=fonts.font(FS_BODY, cjk=True), text_color=Palette.INK,
        )
        self.text.grid(row=0, column=1, sticky="ew", pady=10)
        self.kind = ctk.CTkLabel(
            self.panel, text="", anchor="e", width=40, height=20,
            font=fonts.font(FS_MICRO, "bold", cjk=True), text_color=Palette.MUTED,
        )
        self.kind.grid(row=0, column=2, sticky="e", padx=(6, 14))
        self.place_forget()

    def show(self, message: str, kind: str = "INFO", duration: int = 2600):
        colours = {
            "INFO": (Palette.INK, "提示"),
            "SUCCESS": (Palette.SUCCESS, "完成"),
            "ERROR": (Palette.DANGER, "错误"),
            "WARNING": (Palette.WARNING, "注意"),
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
        self.place(relx=1.0, x=self.WIDTH + 60, y=max(18, host_height - 150), anchor="ne")
        self.lift()

        def tick(i=0):
            if anim != self._anim_token:
                return
            eased = 1 - (1 - min(1.0, i / 12)) ** 3
            self.place_configure(x=int((self.WIDTH + 60) * (1 - eased)) - 18)
            if i < 12:
                self.after(14, lambda: tick(i + 1))
            else:
                self._settle()

        tick()
        self.after(duration, lambda: self.hide(token))

    def _settle(self):
        # The toast has no owner-visible state; the method keeps the shared
        # animation pattern (slide-in -> settle) from raising on Tk.
        pass

    def hide(self, token):
        if token != self._hide_token:
            return
        self._anim_token += 1
        anim = self._anim_token
        start = self.winfo_x() if self.winfo_exists() else -18

        def tick(i=0):
            if anim != self._anim_token:
                return
            eased = 1 - (1 - min(1.0, i / 10)) ** 3
            self.place_configure(x=int(start + (self.WIDTH + 60) * eased))
            if i < 10:
                self.after(14, lambda: tick(i + 1))
            else:
                self.place_forget()

        tick()
