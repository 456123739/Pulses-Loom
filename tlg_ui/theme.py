"""Visual language for Pulses Loom's desktop UI.

One accent family (industrial orange), two grounds (day paper / night ink), and
a flat token set that every palette must define.  Widgets read tokens from the
shared ``Palette`` class; ``apply_theme`` mutates it in place so a running app
can swap palettes without rebuilding the token names.

Rules that keep the UI from drifting back into "assembled from a kit" territory:

* Panels are borderless; depth is a real two-layer soft shadow (see shadow.py)
  plus one tonal step.  In the night palette a 1px hairline replaces the shadow,
  because a shadow cannot carry depth on a near-black page.
* Two corner radii only: controls (RADIUS_SM) and panels (RADIUS_LG).
* Nothing smaller than 11px; monospace is for numbers, paths and version
  strings, never for Chinese text or product names.
"""
from __future__ import annotations

import tkinter.font as tkfont

from .fonts import DISPLAY_FAMILY, register_bundled_display_font


class Palette:
    # Canvas / surfaces
    BG = "#F4F4F1"
    SURFACE = "#FFFFFF"
    SURFACE_ALT = "#F2F2EF"
    SURFACE_SUNKEN = "#E8E8E3"
    SURFACE_SOFT = "#FBFAF7"
    DIVIDER = "#E6E6E1"

    # Ink
    INK = "#21211F"
    INK_HOVER = "#34362F"
    INK_SOFT = "#444441"
    MUTED = "#6D6D68"
    MUTED_LIGHT = "#72726C"

    # Lines
    HAIRLINE = "#E5E5E1"
    HAIRLINE_STRONG = "#DCDED9"

    # Brand: one accent family, shared by both grounds
    ACCENT = "#EB5E28"
    ACCENT_HOVER = "#D24E1B"
    ACTION = "#C74311"
    ACTION_HOVER = "#A83A0C"
    ON_ACTION = "#FFFFFF"
    ACTIVE = "#CE4617"
    SIGNAL = "#C74311"
    SIGNAL_HOVER = "#A83A0C"
    SIGNAL_SOFT = "#FFF2E9"

    # Semantic
    INFO = "#315B63"
    INFO_SOFT = "#E7EFF0"
    SUCCESS = "#3F6B54"
    SUCCESS_SOFT = "#E8F0EA"
    WARNING = "#93602F"
    WARNING_SOFT = "#F4EBDD"
    DANGER = "#9E3B32"
    DANGER_HOVER = "#FEE4E2"
    DANGER_SOFT = "#F5E5E2"

    # Console
    CONSOLE = "#F4F1EA"
    CONSOLE_ALT = "#ECE8DF"
    CONSOLE_TEXT = "#3F423C"
    CONSOLE_MUTED = "#5F6259"
    CONSOLE_LINE = "#D8D1C4"

    # Depth
    SHADOW = "#D9D3C6"
    SHADOW_1 = "#D4CCBE"
    SHADOW_2 = "#DDD6C8"
    SHADOW_3 = "#E5DFD4"
    SHADOW_INK = "#2E2A22"
    HIGHLIGHT = "#FFFFFF"

    # Status scene (painted behind the progress readout)
    SCENE_INK = "#21211F"
    SCENE_DETAIL = "#544E49"
    SCENE_MUTED = "#69615A"
    SCENE_TRACK = "#E8E2D9"
    SCENE_RULE = "#E6DFD5"
    SCENE_EDGE = "#DCD4C9"

    # Switches / focus
    SWITCH_OFF = "#929390"
    FOCUS = "#21211F"


PALETTES = {
    # Day paper: warm neutral, ink text, industrial orange accent.
    "ink": {
        "BG": "#F4F4F1", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F2F2EF",
        "SURFACE_SUNKEN": "#E8E8E3", "SURFACE_SOFT": "#FBFAF7", "DIVIDER": "#E6E6E1",
        "INK": "#21211F", "INK_HOVER": "#34362F", "INK_SOFT": "#444441",
        "MUTED": "#6D6D68", "MUTED_LIGHT": "#72726C",
        "HAIRLINE": "#E5E5E1", "HAIRLINE_STRONG": "#DCDED9",
        "ACCENT": "#EB5E28", "ACCENT_HOVER": "#D24E1B",
        "ACTION": "#C74311", "ACTION_HOVER": "#A83A0C", "ON_ACTION": "#FFFFFF",
        "ACTIVE": "#CE4617",
        "SIGNAL": "#C74311", "SIGNAL_HOVER": "#A83A0C", "SIGNAL_SOFT": "#FFF2E9",
        "INFO": "#315B63", "INFO_SOFT": "#E7EFF0",
        "SUCCESS": "#3F6B54", "SUCCESS_SOFT": "#E8F0EA",
        "WARNING": "#93602F", "WARNING_SOFT": "#F4EBDD",
        "DANGER": "#9E3B32", "DANGER_HOVER": "#FEE4E2", "DANGER_SOFT": "#F5E5E2",
        "CONSOLE": "#F4F1EA", "CONSOLE_ALT": "#ECE8DF",
        "CONSOLE_TEXT": "#3F423C", "CONSOLE_MUTED": "#5F6259", "CONSOLE_LINE": "#D8D1C4",
        "SHADOW": "#D9D3C6", "SHADOW_1": "#D4CCBE", "SHADOW_2": "#DDD6C8",
        "SHADOW_3": "#E5DFD4", "SHADOW_INK": "#2E2A22", "HIGHLIGHT": "#FFFFFF",
        "SCENE_INK": "#21211F", "SCENE_DETAIL": "#544E49", "SCENE_MUTED": "#69615A",
        "SCENE_TRACK": "#E8E2D9", "SCENE_RULE": "#E6DFD5", "SCENE_EDGE": "#DCD4C9",
        "SWITCH_OFF": "#929390", "FOCUS": "#21211F",
    },
    # Cool mist: graphite and steel, same accent so the product stays one thing.
    "frost": {
        "BG": "#F0F3F6", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F5F7FA",
        "SURFACE_SUNKEN": "#E7EBF1", "SURFACE_SOFT": "#FAFBFD", "DIVIDER": "#E3E8EE",
        "INK": "#171A1F", "INK_HOVER": "#2A2F36", "INK_SOFT": "#40464E",
        "MUTED": "#626A74", "MUTED_LIGHT": "#6E7680",
        "HAIRLINE": "#DFE4EB", "HAIRLINE_STRONG": "#C5CCD6",
        "ACCENT": "#EB5E28", "ACCENT_HOVER": "#D24E1B",
        "ACTION": "#C74311", "ACTION_HOVER": "#A83A0C", "ON_ACTION": "#FFFFFF",
        "ACTIVE": "#CE4617",
        "SIGNAL": "#C74311", "SIGNAL_HOVER": "#A83A0C", "SIGNAL_SOFT": "#FFF2E9",
        "INFO": "#2B6F8E", "INFO_SOFT": "#E8F1F6",
        "SUCCESS": "#3D7460", "SUCCESS_SOFT": "#EAF1EE",
        "WARNING": "#8E642F", "WARNING_SOFT": "#F5EFE3",
        "DANGER": "#A94C46", "DANGER_HOVER": "#FBE7E5", "DANGER_SOFT": "#F8E9E7",
        "CONSOLE": "#FAFBFD", "CONSOLE_ALT": "#F0F3F7",
        "CONSOLE_TEXT": "#313A44", "CONSOLE_MUTED": "#626A74", "CONSOLE_LINE": "#DCE2E9",
        "SHADOW": "#D6DCE4", "SHADOW_1": "#CFD6DF", "SHADOW_2": "#D8DEE6",
        "SHADOW_3": "#E1E6EC", "SHADOW_INK": "#1E2A33", "HIGHLIGHT": "#FFFFFF",
        "SCENE_INK": "#171A1F", "SCENE_DETAIL": "#49525C", "SCENE_MUTED": "#5F6974",
        "SCENE_TRACK": "#E1E7EF", "SCENE_RULE": "#DFE5EE", "SCENE_EDGE": "#D5DCE6",
        "SWITCH_OFF": "#929390", "FOCUS": "#171A1F",
    },
    # Celadon glaze: pale green paper, deep green ink.
    "celadon": {
        "BG": "#EFF3EE", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F4F7F3",
        "SURFACE_SUNKEN": "#E6ECE3", "SURFACE_SOFT": "#F9FBF8", "DIVIDER": "#E2E8DE",
        "INK": "#1B2420", "INK_HOVER": "#2F3A34", "INK_SOFT": "#414D47",
        "MUTED": "#5F6B64", "MUTED_LIGHT": "#6C786F",
        "HAIRLINE": "#DEE5DA", "HAIRLINE_STRONG": "#C4CEC1",
        "ACCENT": "#EB5E28", "ACCENT_HOVER": "#D24E1B",
        "ACTION": "#C74311", "ACTION_HOVER": "#A83A0C", "ON_ACTION": "#FFFFFF",
        "ACTIVE": "#CE4617",
        "SIGNAL": "#C74311", "SIGNAL_HOVER": "#A83A0C", "SIGNAL_SOFT": "#FFF2E9",
        "INFO": "#4B6E68", "INFO_SOFT": "#EAF1EF",
        "SUCCESS": "#3F6B54", "SUCCESS_SOFT": "#EAF1EC",
        "WARNING": "#8A6432", "WARNING_SOFT": "#F4EEE2",
        "DANGER": "#96463F", "DANGER_HOVER": "#FAE7E4", "DANGER_SOFT": "#F7E9E6",
        "CONSOLE": "#F9FBF8", "CONSOLE_ALT": "#EFF3ED",
        "CONSOLE_TEXT": "#313B35", "CONSOLE_MUTED": "#5F6B64", "CONSOLE_LINE": "#D9E1D5",
        "SHADOW": "#D5DCD2", "SHADOW_1": "#CED6CB", "SHADOW_2": "#D7DED4",
        "SHADOW_3": "#E0E6DD", "SHADOW_INK": "#232E27", "HIGHLIGHT": "#FFFFFF",
        "SCENE_INK": "#1B2420", "SCENE_DETAIL": "#46524B", "SCENE_MUTED": "#5D6961",
        "SCENE_TRACK": "#DFE7DB", "SCENE_RULE": "#DDE5D9", "SCENE_EDGE": "#D3DCD0",
        "SWITCH_OFF": "#929390", "FOCUS": "#1B2420",
    },
    # Night: warm black page, paper-bright ink, the same orange lifted for contrast.
    "midnight": {
        "BG": "#141514", "SURFACE": "#1D1E1C", "SURFACE_ALT": "#232422",
        "SURFACE_SUNKEN": "#101110", "SURFACE_SOFT": "#191A18", "DIVIDER": "#2E2F2C",
        "INK": "#F2F0EA", "INK_HOVER": "#FFFFFF", "INK_SOFT": "#CFCCC4",
        "MUTED": "#9A968C", "MUTED_LIGHT": "#8C897F",
        "HAIRLINE": "#2E2F2C", "HAIRLINE_STRONG": "#474540",
        "ACCENT": "#FF895B", "ACCENT_HOVER": "#FFA07A",
        "ACTION": "#C2410F", "ACTION_HOVER": "#B23C0D", "ON_ACTION": "#FFF3EC",
        "ACTIVE": "#FF895B",
        "SIGNAL": "#FF895B", "SIGNAL_HOVER": "#FFA07A", "SIGNAL_SOFT": "#2E211B",
        "INFO": "#8FB3C4", "INFO_SOFT": "#1A262C",
        "SUCCESS": "#8FBF9E", "SUCCESS_SOFT": "#1A2620",
        "WARNING": "#D8B56B", "WARNING_SOFT": "#2B2418",
        "DANGER": "#E08B84", "DANGER_HOVER": "#6E3330", "DANGER_SOFT": "#2E1D1C",
        "CONSOLE": "#191A18", "CONSOLE_ALT": "#212220",
        "CONSOLE_TEXT": "#E8E2D8", "CONSOLE_MUTED": "#9A968C", "CONSOLE_LINE": "#2E2F2C",
        "SHADOW": "#0B0C0B", "SHADOW_1": "#0D0E0D", "SHADOW_2": "#111211",
        "SHADOW_3": "#161716", "SHADOW_INK": "#000000", "HIGHLIGHT": "#3A3833",
        "SCENE_INK": "#F7F9FF", "SCENE_DETAIL": "#D8DEEE", "SCENE_MUTED": "#BDC6DB",
        "SCENE_TRACK": "#41495E", "SCENE_RULE": "#373E51", "SCENE_EDGE": "#30374B",
        "SWITCH_OFF": "#7E7F7A", "FOCUS": "#F2F0EA",
    },
}


def apply_theme(name: str) -> str:
    """Apply one of the shipped palettes to the shared Palette class."""
    palette = PALETTES.get(name)
    if palette is None:
        palette = PALETTES["ink"]
        name = "ink"
    for key, value in palette.items():
        setattr(Palette, key, value)
    # PAGE is the legacy name for the page ground; keep it in step so a widget
    # painted from it cannot stay on the previous palette's colour.
    Palette.PAGE = Palette.BG
    return name


# Backwards-compatible aliases used by older call sites.
def _alias() -> None:
    Palette.PAGE = getattr(Palette, "BG", "#F7F7F5")


_alias()


class TypeBook:
    """Resolve platform fonts without assuming a specific OS.

    On Windows this lands on Segoe UI + Microsoft YaHei UI + Consolas; on macOS
    on SF Pro + PingFang + SF Mono. Returns plain ``(family, size, weight)``
    tuples, which is what CustomTkinter accepts for every widget.
    """

    def __init__(self, root):
        # Load the bundled Kai display face before Tk enumerates families.
        register_bundled_display_font()
        families = set(tkfont.families(root))
        self.ui = self._pick(
            families,
            ["SF Pro Display", "SF Pro Text", "Segoe UI Variable", "Segoe UI",
             "Helvetica Neue", "Helvetica", "Arial", "Noto Sans", "Droid Sans Fallback"],
            "TkDefaultFont",
        )
        self.mono = self._pick(
            families,
            ["SF Mono", "JetBrains Mono", "Cascadia Code", "Consolas",
             "Menlo", "Noto Sans Mono", "DejaVu Sans Mono"],
            "TkFixedFont",
        )
        self.cjk = self._pick(
            families,
            ["PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Hiragino Sans GB",
             "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Micro Hei",
             "Droid Sans Fallback"],
            self.ui,
        )
        # Display titles only: a real Kai (楷书) face carries the brand voice.
        # Controls, labels, data and anything small stay on the UI/mono faces.
        self.display = self._pick(
            families,
            [DISPLAY_FAMILY, "LXGW WenKai", "LXGW WenKai Screen",
             "Kaiti SC", "STKaiti", "KaiTi", "楷体", "AR PL UKai CN"],
            self.cjk,
        )

    @staticmethod
    def _pick(families, preferred, fallback):
        for name in preferred:
            if name in families:
                return name
        return fallback

    def font(self, size=13, weight="normal", mono=False, cjk=False, display=False):
        if display:
            family = self.display
        else:
            family = self.mono if mono else (self.cjk if cjk else self.ui)
        return (family, size, weight)


S1, S2, S3, S4, S5, S6 = 4, 8, 12, 16, 24, 32
RADIUS_SM = 8
RADIUS_MD = 10
RADIUS_LG = 14
RADIUS_CARD = 14
RADIUS_PILL = 999

# One type scale; nothing below 11px is allowed in the UI.
FS_XS = 11
FS_MICRO = 12
FS_BODY = 13
FS_ROW = 14
FS_HEADING = 15
FS_TITLE = 20
FS_DISPLAY = 24
FS_HERO = 30


def flat_button_kwargs(kind="primary"):
    """Shared button styling, kept here so every control feels related."""
    if kind == "primary":
        return dict(
            fg_color=Palette.INK, hover_color=Palette.INK_HOVER,
            text_color=Palette.SURFACE, border_width=0, corner_radius=RADIUS_SM,
        )
    if kind == "signal":
        return dict(
            fg_color=Palette.ACTION, hover_color=Palette.ACTION_HOVER,
            text_color=Palette.ON_ACTION, border_width=0, corner_radius=RADIUS_SM,
        )
    if kind == "secondary":
        return dict(
            fg_color=Palette.SURFACE, hover_color=Palette.SURFACE_ALT,
            text_color=Palette.INK, border_color=Palette.HAIRLINE_STRONG,
            border_width=1, corner_radius=RADIUS_SM,
        )
    if kind == "ghost":
        return dict(
            fg_color="transparent", hover_color=Palette.SURFACE_SUNKEN,
            text_color=Palette.INK_SOFT, border_width=0, corner_radius=RADIUS_SM,
        )
    if kind == "danger":
        return dict(
            fg_color=Palette.DANGER_SOFT, hover_color=Palette.DANGER_HOVER,
            text_color=Palette.DANGER, border_color=Palette.DANGER,
            border_width=1, corner_radius=RADIUS_SM,
        )
    raise ValueError(kind)
