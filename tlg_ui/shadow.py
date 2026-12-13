"""Real soft shadows for CustomTkinter surfaces.

Tk has no box-shadow and no blur filter, so the previous implementation faked
depth with stacked solid frames offset by 2/4/6px. That produces a hard,
one-sided "box lid" edge and was the main source of the cheap plastic feel.

Here the falloff is drawn for real: concentric rounded rectangles grown outward
from the surface edge, each blended from the shadow ink toward the page colour
with a quadratic roll-off. Two layers are used, following the ambient + key
model Apple and Material both use:

* **ambient** – centrelass, wide, very low opacity: contact with the page
* **key**     – small downward offset, tighter, slightly stronger: one light
                source from above

The surface itself stays borderless; only the shadow communicates elevation.
"""
from __future__ import annotations

import math
import tkinter as tk

from .theme import Palette


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _blend(bottom: str, top: str, alpha: float) -> str:
    """Composite `top` over `bottom` at `alpha` (0..1) and return hex."""
    if alpha <= 0:
        return bottom
    br, bg, bb = _hex_to_rgb(bottom)
    tr, tg, tb = _hex_to_rgb(top)
    return "#{:02X}{:02X}{:02X}".format(
        round(br + (tr - br) * alpha),
        round(bg + (tg - bg) * alpha),
        round(bb + (tb - bb) * alpha),
    )


def _rounded_points(x0, y0, x1, y1, radius, steps=6):
    radius = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    if radius <= 0.5:
        return [x0, y0, x1, y0, x1, y1, x0, y1]
    points: list[float] = []
    for cx, cy, start, end in (
        (x1 - radius, y0 + radius, -90, 0),
        (x1 - radius, y1 - radius, 0, 90),
        (x0 + radius, y1 - radius, 90, 180),
        (x0 + radius, y0 + radius, 180, 270),
    ):
        for step in range(steps + 1):
            angle = math.radians(start + (end - start) * step / steps)
            points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


class SoftShadow(tk.Canvas):
    """A blurred-looking shadow drawn around a surface rect."""

    def __init__(self, parent, *, bg: str, ink: str, inset: int = 8,
                 radius: int = 10, opacity: float = 0.07,
                 offset: tuple[int, int] = (0, 2), rings: int = 9):
        super().__init__(parent, highlightthickness=0, bd=0, bg=bg, takefocus=0)
        self._bg = bg
        self._ink = ink
        self._inset = max(3, inset)
        self._radius = radius
        self._opacity = opacity
        self._offset = offset
        self._rings = max(4, rings)
        self.bind("<Configure>", lambda _event: self._redraw())

    def configure_shadow(self, *, bg=None, ink=None, opacity=None, offset=None):
        if bg is not None:
            self._bg = bg
            super().configure(bg=bg)
        if ink is not None:
            self._ink = ink
        if opacity is not None:
            self._opacity = opacity
        if offset is not None:
            self._offset = offset
        self._redraw()

    def _redraw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        inset = self._inset
        if width <= inset * 2 + 4 or height <= inset * 2 + 4:
            return
        ox, oy = self._offset
        left, top = inset + ox, inset + oy
        right, bottom = width - inset + ox, height - inset + oy
        # Step 0 must overlap the surface by 1px: the key layer is offset
        # downward, so a zero-overlap ring leaves an unpainted band of page
        # colour between the card and its own shadow (a visible seam).
        for step in range(self._rings, -1, -1):
            grow = inset * step / self._rings - (4 if step == 0 else 0)
            alpha = self._opacity * (1 - step / self._rings) ** 1.9
            colour = _blend(self._bg, self._ink, alpha)
            self.create_polygon(
                _rounded_points(left - grow, top - grow, right + grow, bottom + grow,
                                self._radius + grow),
                fill=colour, outline="", smooth=True,
            )


def make_shadow_layers(host, *, inset=8, radius=10, ambient=0.085, key=0.13,
                       key_offset=(0, 2), bg=None, ink=None):
    """Two stacked shadows: wide ambient + tight key, both behind the surface."""
    bg = bg or Palette.BG
    ink = ink or Palette.SHADOW_INK
    ambient_layer = SoftShadow(
        host, bg=bg, ink=ink, inset=inset + 6, radius=radius,
        opacity=ambient, offset=(0, -1), rings=14,
    )
    key_layer = SoftShadow(
        host, bg=bg, ink=ink, inset=inset, radius=radius,
        opacity=key, offset=key_offset, rings=12,
    )
    ambient_layer.place(x=0, y=0, relwidth=1, relheight=1)
    key_layer.place(x=0, y=0, relwidth=1, relheight=1)
    return ambient_layer, key_layer
