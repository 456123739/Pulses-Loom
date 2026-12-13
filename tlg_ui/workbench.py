"""Native renderers for the workbench. The packaged desktop app does not need Pillow."""
from __future__ import annotations

import tkinter as tk
from fractions import Fraction
from pathlib import Path

import customtkinter as ctk

from .shadow import _blend
from .theme import Palette


class Icon(ctk.CTkImage):
    """CTk's scaling interface backed by Tk PNGs instead of ImageTk."""

    def __init__(self, root, path: Path, zoom: int = 1):
        self._light_image = self._dark_image = tk.PhotoImage(master=root, file=str(path))
        self._size = (self._light_image.width() * zoom, self._light_image.height() * zoom)
        self._configure_callback_list = []
        self._cache = {1: self._light_image}
        self._zoom = zoom

    def create_scaled_photo_image(self, widget_scaling, appearance_mode):
        # Snap to whole multiples: a 5:2 factor turns a 16px sprite into 40px with
        # alternating 2/3px blocks, i.e. the pixel grid stops being a grid.
        factor = Fraction(max(1, round(self._zoom * widget_scaling)))
        if factor not in self._cache:
            scaled = self._light_image.zoom(factor.numerator)
            self._cache[factor] = scaled.subsample(factor.denominator)
        return self._cache[factor]


class Artwork:
    def __init__(self, root, theme_name):
        self.root = root
        self.dark = theme_name == "midnight"
        self.directory = Path(__file__).resolve().parents[1] / "assets" / "workbench"
        self.cache = {}

    def path(self, name):
        path = self.directory / (name + ".png")
        dark_path = path.with_stem(name + "-dark")
        return dark_path if self.dark and dark_path.is_file() else path

    def __call__(self, name):
        if name not in self.cache:
            zoom = 1
            self.cache[name] = Icon(self.root, self.path(name), zoom)
        return self.cache[name]


class Toggle(ctk.CTkFrame):
    """Compact, keyboard-accessible switch bound to a workbench option."""

    def __init__(self, parent, variable, command):
        super().__init__(parent, width=40, height=24, corner_radius=12, cursor="hand2")
        self.variable, self.command = variable, command
        self.enabled = True
        self.thumb = ctk.CTkFrame(self, width=18, height=18, corner_radius=9,
                                  fg_color=Palette.SURFACE, cursor="hand2")
        self._trace = variable.trace_add("write", self._draw_switch)
        self._draw_switch()
        for control in (self, self.thumb):
            control.bind("<Button-1>", self.toggle)
        tk.Frame.configure(self, takefocus=1)
        tk.Frame.bind(self, "<space>", self.toggle)
        tk.Frame.bind(self, "<FocusIn>", lambda _: self.configure(border_width=2, border_color=Palette.FOCUS))
        tk.Frame.bind(self, "<FocusOut>", lambda _: self.configure(border_width=0))

    def _draw_switch(self, *_):
        checked = self.variable.get()
        color = Palette.ACCENT if checked else Palette.SWITCH_OFF
        if not self.enabled:
            # a disabled ON switch keeps a 40% accent tint: same hue, clearly
            # not interactive, and it no longer reads as "on and clickable"
            color = _blend(Palette.SURFACE, Palette.ACCENT, 0.38) if checked else Palette.SURFACE_SUNKEN
        self.configure(fg_color=color)
        self.thumb.place(relx=.70 if checked else .30, rely=.5, anchor="center")

    def toggle(self, event=None):
        if self.enabled:
            self.variable.set(not self.variable.get())
            self.command()

    def configure(self, **kwargs):
        if "state" in kwargs:
            self.enabled = kwargs.pop("state") != "disabled"
            tk.Frame.configure(self, takefocus=int(self.enabled))
            self._draw_switch()
        if kwargs:
            super().configure(**kwargs)

    def destroy(self):
        self.variable.trace_remove("write", self._trace)
        super().destroy()


class StatusPanel(tk.Canvas):
    """The pixel sky, progress and counters share one surface and scale together."""

    def __init__(self, parent, fonts, art):
        self.sky = tk.PhotoImage(master=parent, file=str(art.path("landscape")))
        # The outermost pixel is the solid fade colour of each landscape.
        self.background = "#%02x%02x%02x" % self.sky.get(0, 0)
        super().__init__(parent, width=1, height=1, bd=0, highlightthickness=0,
                         background=self.background)
        self.fonts, self.art = fonts, art
        self._scale = parent._get_widget_scaling
        ink = Palette.SCENE_INK
        detail = Palette.SCENE_DETAIL
        muted = Palette.SCENE_MUTED
        track = Palette.SCENE_TRACK
        separator = Palette.SCENE_RULE
        self._scene = self.create_image(0, 0, anchor="nw")
        self._pulse = self.create_image(0, 0, anchor="w")
        self._heading = self.create_text(0, 0, text="运行状态", anchor="w", fill=ink)
        self._title = self.create_text(0, 0, text="等待配置", anchor="w", fill=ink)
        self._package = self.create_text(0, 0, anchor="w", fill=detail)
        self._percent = self.create_text(0, 0, text="0%", anchor="w", fill=ink)
        self._clock = self.create_image(0, 0, anchor="e")
        self._time = self.create_text(0, 0, text="00:00", anchor="e", fill=detail)
        self._track = self.create_line(0, 0, 1, 0, capstyle="round", fill=track)
        self._bar = self.create_line(0, 0, 1, 0, capstyle="round",
                                     fill=Palette.ACTIVE if art.dark else Palette.ACCENT)
        self._counts = [self.create_text(0, 0, text="0", fill=ink) for _ in range(3)]
        self._labels = [self.create_text(0, 0, text=s, fill=muted) for s in ("枪械", "配件", "近战")]
        self._lines = [self.create_line(0, 0, 0, 1, fill=separator) for _ in range(2)]
        self.ratio = 0.0
        self._size = (0, 0, 1)
        self._package_text = ""
        self.bind("<Configure>", self._resize)

    # Keep the standard label interface used by the CLI compatibility layer and UI tests.
    def cget(self, key):
        if key == "text":
            return self.itemcget(self._title, "text")
        return super().cget(key)

    def configure(self, cnf=None, **kwargs):
        if "text" in kwargs:
            text = kwargs.pop("text")
            if text != self.cget("text"):
                self.itemconfigure(self._title, text=text)
                self._fit_caption()
        if "text_color" in kwargs:
            self.itemconfigure(self._title, fill=kwargs.pop("text_color"))
        if cnf is not None or kwargs:
            return super().configure(cnf, **kwargs)

    def _fit_caption(self):
        """One fixed headline size; the caption may use the full text column.

        The old version divided 42% of the panel by the character count, so the
        headline shrank from 27px to 18px when the message got longer and the
        explanatory sentence was always ellipsized.
        """
        width, _, scale = self._size
        if not width:
            return
        size = round(22 * scale)
        available = max(120, width - 2 * round(25 * scale))
        self.itemconfigure(self._title, font=(self.fonts.cjk, -size, "bold"))
        text = self._package_text
        if text:
            font = self.itemcget(self._package, "font")
            measure = lambda value: self.tk.call("font", "measure", font, value)
            if measure(text) > available:
                while text and measure(text + "…") > available:
                    text = text[:-1]
                text += "…"
        self.itemconfigure(self._package, text=text)

    def _resize(self, event):
        width, height = event.width, event.height
        scale = self._scale()
        if width < 40 or height < 40 or (width, height, scale) == self._size:
            return
        self._size = (width, height, scale)
        px = lambda n: round(n * scale)
        font = lambda size, bold=False: (self.fonts.cjk, -px(size), "bold" if bold else "normal")
        pad, bottom = px(25), height - px(18)
        # Resize the tiny sprite with nearest-neighbour sampling. Only use the sky
        # at the top, leaving the lower third free for live numbers.
        sky_h = min(round(height * .68), round(width * .49))
        self._image = self._stretch(width, sky_h)
        self.itemconfigure(self._scene, image=self._image)
        self.itemconfigure(self._pulse, image=self.art("pulse").create_scaled_photo_image(scale, ""))
        self.itemconfigure(self._clock, image=self.art("clock").create_scaled_photo_image(scale*.8, ""))
        self.coords(self._pulse, pad, px(34))
        self.coords(self._heading, pad+px(28), px(34))
        self.itemconfigure(self._heading, font=font(16, True))
        self.coords(self._title, pad, px(80))
        self.coords(self._package, pad, px(111))
        self.itemconfigure(self._package, font=font(12))
        self._fit_caption()
        for item in (self._percent, self._time):
            self.itemconfigure(item, font=(self.fonts.ui, -px(14), "bold"))
        self.coords(self._time, width-pad, bottom-px(101))
        self.coords(self._clock, width-pad-px(47), bottom-px(101))
        self.coords(self._percent, pad, bottom-px(101))
        self.coords(self._track, pad+2, bottom-px(79), width-pad-2, bottom-px(79))
        for item in (self._track, self._bar):
            self.itemconfigure(item, width=px(5))
        self._paint_progress()
        col = (width - px(28)) / 3
        for i, (n, label) in enumerate(zip(self._counts, self._labels)):
            x = px(14) + col * (i + .5)
            self.coords(n, x, bottom-px(41))
            self.coords(label, x, bottom-px(11))
            self.itemconfigure(n, font=(self.fonts.ui, -px(28), "bold"))
            self.itemconfigure(label, font=font(13))
            if i:
                edge = x - col / 2
                self.coords(self._lines[i-1], edge, bottom-px(48), edge, bottom-px(10))
        # The mask and the thin outline share the same rounded edge.
        self.delete("corner")
        r = px(16)
        edge = Palette.SCENE_EDGE
        self.create_line(0, r, 0, height-r, fill=edge, tags="corner")
        self.create_line(width-1, r, width-1, height-r, fill=edge, tags="corner")
        previous = width // 2
        for y in range(r):
            extent = round(r - (r*r - (r-y-.5)**2)**.5)
            for yy in (y, height-y-1):
                for x in (0, width-extent):
                    self.create_rectangle(x, yy, x+extent, yy+1, width=0,
                                          fill=Palette.PAGE, tags="corner")
                for x in (extent, width-previous-1):
                    self.create_rectangle(x, yy, x+previous-extent+1, yy+1,
                                          width=0, fill=edge, tags="corner")
            previous = extent

    def _stretch(self, width, height):
        # Opaque PPM data can be resampled once per resize without Python
        # callbacks per displayed pixel or a dependency on an image library.
        sw, sh = self.sky.width(), self.sky.height()
        data = self.tk.call(str(self.sky), "data", "-format", "ppm")[-sw*sh*3:]
        offsets = [3 * (x * sw // width) for x in range(width)]
        rows = []
        for y in range(sh):
            row = data[y*sw*3:(y+1)*sw*3]
            rows.append(b"".join(row[x:x+3] for x in offsets))
        pixels = b"".join(rows[y*sh//height] for y in range(height))
        header = f"P6\n{width} {height}\n255\n".encode("ascii")
        return tk.PhotoImage(master=self, data=header + pixels, format="ppm")

    def _paint_progress(self):
        x, y, right, _ = self.coords(self._track)
        self.coords(self._bar, x, y, x+(right-x)*self.ratio, y)
        self.itemconfigure(self._bar, state="normal" if self.ratio else "hidden")

    def progress(self, done, total):
        self.ratio = max(0., min(1., done / total)) if total else 0.
        self.itemconfigure(self._percent, text=f"{self.ratio:.0%}")
        self._paint_progress()

    def detail(self, text=""):
        if text != self._package_text:
            self._package_text = text
            self._fit_caption()

    def elapsed(self, text):
        self.itemconfigure(self._time, text=text)

    def metrics(self, *values):
        for item, value in zip(self._counts, values):
            self.itemconfigure(item, text=str(value))
