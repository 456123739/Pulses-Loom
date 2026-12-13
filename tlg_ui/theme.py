"""Visual language for TLG's modern desktop UI.

The palette is deliberately mostly monochrome: warm white surfaces, near-black
ink, one restrained industrial-orange signal colour.  It borrows the quiet
confidence of Apple product UI and the functional, high-contrast instrumentation
of hard science-fiction control rooms.
"""
from __future__ import annotations

import tkinter.font as tkfont


class Palette:
    # Canvas / surfaces
    BG = "#F1F0EC"
    SURFACE = "#FFFFFF"
    SURFACE_ALT = "#F4F3EF"
    SURFACE_SUNKEN = "#E9E7E1"
    SURFACE_SOFT = "#FAF9F6"
    DIVIDER = "#E5E3DC"

    # Ink
    INK = "#20221E"
    INK_HOVER = "#34362F"
    INK_SOFT = "#4D5049"
    MUTED = "#7C7F76"
    MUTED_LIGHT = "#A4A69C"

    # Lines
    HAIRLINE = "#E2E0D9"
    HAIRLINE_STRONG = "#CFCCC4"

    # Signal colours
    SIGNAL = "#A74432"
    SIGNAL_HOVER = "#873427"
    SIGNAL_SOFT = "#F5E8E3"
    INFO = "#315B63"
    INFO_SOFT = "#E7EFF0"
    SUCCESS = "#3F6B54"
    SUCCESS_SOFT = "#E8F0EA"
    WARNING = "#93602F"
    WARNING_SOFT = "#F4EBDD"
    DANGER = "#9E3B32"
    DANGER_HOVER = "#FEE4E2"
    DANGER_SOFT = "#F5E5E2"

    # Dark console
    CONSOLE = "#F4F1EA"
    CONSOLE_ALT = "#ECE8DF"
    CONSOLE_TEXT = "#3F423C"
    CONSOLE_MUTED = "#5F6259"
    CONSOLE_LINE = "#D8D1C4"

    # Raised surfaces (ink-wash paper / cool alloy / celadon glaze)
    SHADOW = "#D9D6CE"
    SHADOW_1 = "#D4D1C8"
    SHADOW_2 = "#DDDAD2"
    SHADOW_3 = "#E5E2DB"
    SHADOW_INK = "#2E2A22"
    HIGHLIGHT = "#FFFFFF"


PALETTES = {
    # Warm rice paper, charcoal ink, vermilion seal. The default.
    "ink": {
        "BG": "#F1F0EC", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F4F3EF",
        "SURFACE_SUNKEN": "#E9E7E1", "SURFACE_SOFT": "#FAF9F6", "DIVIDER": "#E5E3DC",
        "INK": "#1F1F1D", "INK_HOVER": "#33332F", "INK_SOFT": "#4A4A45",
        "MUTED": "#6B6A63", "MUTED_LIGHT": "#8E8C84",
        "HAIRLINE": "#E2E0D9", "HAIRLINE_STRONG": "#CFCCC4",
        "SIGNAL": "#A74432", "SIGNAL_HOVER": "#88362A", "SIGNAL_SOFT": "#F6E9E5",
        "INFO": "#315B63", "INFO_SOFT": "#E9EFF0",
        "SUCCESS": "#3F6B54", "SUCCESS_SOFT": "#EAF0EB",
        "WARNING": "#8C5D2E", "WARNING_SOFT": "#F5EEE1",
        "DANGER": "#9E3B32", "DANGER_HOVER": "#FBE6E3", "DANGER_SOFT": "#F7E8E5",
        "CONSOLE": "#FAF9F6", "CONSOLE_ALT": "#F1F0EB",
        "CONSOLE_TEXT": "#3A3A35", "CONSOLE_MUTED": "#6B6A63",
        "CONSOLE_LINE": "#DEDCD4",
        "SHADOW": "#D9D6CE", "SHADOW_1": "#D4D1C8", "SHADOW_2": "#DDDAD2",
        "SHADOW_3": "#E5E2DB", "SHADOW_INK": "#2E2A22", "HIGHLIGHT": "#FFFFFF",
    },
    # Cool mist, graphite and steel blue. More instrument-panel than paper.
    "frost": {
        "BG": "#F2F4F7", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F5F7FA",
        "SURFACE_SUNKEN": "#E7EBF1", "SURFACE_SOFT": "#FAFBFD", "DIVIDER": "#E3E8EE",
        "INK": "#171A1F", "INK_HOVER": "#2A2F36", "INK_SOFT": "#40464E",
        "MUTED": "#626A74", "MUTED_LIGHT": "#8A929C",
        "HAIRLINE": "#DFE4EB", "HAIRLINE_STRONG": "#C5CCD6",
        "SIGNAL": "#2F6F8F", "SIGNAL_HOVER": "#255B75", "SIGNAL_SOFT": "#E7F0F5",
        "INFO": "#2B6F8E", "INFO_SOFT": "#E8F1F6",
        "SUCCESS": "#3D7460", "SUCCESS_SOFT": "#EAF1EE",
        "WARNING": "#8E642F", "WARNING_SOFT": "#F5EFE3",
        "DANGER": "#A94C46", "DANGER_HOVER": "#FBE7E5", "DANGER_SOFT": "#F8E9E7",
        "CONSOLE": "#FAFBFD", "CONSOLE_ALT": "#F0F3F7",
        "CONSOLE_TEXT": "#313A44", "CONSOLE_MUTED": "#626A74",
        "CONSOLE_LINE": "#DCE2E9",
        "SHADOW": "#D6DCE4", "SHADOW_1": "#CFD6DF", "SHADOW_2": "#D8DEE6",
        "SHADOW_3": "#E1E6EC", "SHADOW_INK": "#1E2A33", "HIGHLIGHT": "#FFFFFF",
    },
    # Pale celadon glaze, deep green ink, restrained bronze.
    "celadon": {
        "BG": "#F1F4F0", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F4F7F3",
        "SURFACE_SUNKEN": "#E6ECE3", "SURFACE_SOFT": "#F9FBF8", "DIVIDER": "#E2E8DE",
        "INK": "#1B2420", "INK_HOVER": "#2F3A34", "INK_SOFT": "#414D47",
        "MUTED": "#5F6B64", "MUTED_LIGHT": "#88948C",
        "HAIRLINE": "#DEE5DA", "HAIRLINE_STRONG": "#C4CEC1",
        "SIGNAL": "#3F6B54", "SIGNAL_HOVER": "#335846", "SIGNAL_SOFT": "#EAF1EC",
        "INFO": "#4B6E68", "INFO_SOFT": "#EAF1EF",
        "SUCCESS": "#3F6B54", "SUCCESS_SOFT": "#EAF1EC",
        "WARNING": "#8A6432", "WARNING_SOFT": "#F4EEE2",
        "DANGER": "#96463F", "DANGER_HOVER": "#FAE7E4", "DANGER_SOFT": "#F7E9E6",
        "CONSOLE": "#F9FBF8", "CONSOLE_ALT": "#EFF3ED",
        "CONSOLE_TEXT": "#313B35", "CONSOLE_MUTED": "#5F6B64",
        "CONSOLE_LINE": "#D9E1D5",
        "SHADOW": "#D5DCD2", "SHADOW_1": "#CED6CB", "SHADOW_2": "#D7DED4",
        "SHADOW_3": "#E0E6DD", "SHADOW_INK": "#232E27", "HIGHLIGHT": "#FFFFFF",
    },
    # Deep cool navy, ice-blue instrument light. The night half of the
    # day/night pair; deliberately not pure black.
    "midnight": {
        "BG": "#141312", "SURFACE": "#1F1D1B", "SURFACE_ALT": "#262320",
        "SURFACE_SUNKEN": "#100F0E", "SURFACE_SOFT": "#1B1917", "DIVIDER": "#302C28",
        "INK": "#F2EDE4", "INK_HOVER": "#FFFFFF", "INK_SOFT": "#CFC7BB",
        "MUTED": "#9A9186", "MUTED_LIGHT": "#766E64",
        "HAIRLINE": "#302C28", "HAIRLINE_STRONG": "#463F38",
        "SIGNAL": "#C9704E", "SIGNAL_HOVER": "#DC8560", "SIGNAL_SOFT": "#2E211B",
        "INFO": "#8FB3C4", "INFO_SOFT": "#1A262C",
        "SUCCESS": "#8FBF9E", "SUCCESS_SOFT": "#1A2620",
        "WARNING": "#D8B56B", "WARNING_SOFT": "#2B2418",
        "DANGER": "#E08B84", "DANGER_HOVER": "#6E3330", "DANGER_SOFT": "#2E1D1C",
        "CONSOLE": "#191716", "CONSOLE_ALT": "#211E1B",
        "CONSOLE_TEXT": "#E8E2D8", "CONSOLE_MUTED": "#9A9186",
        "CONSOLE_LINE": "#302C28",
        "SHADOW": "#0B0A09", "SHADOW_1": "#0D0C0B", "SHADOW_2": "#110F0E",
        "SHADOW_3": "#161413", "SHADOW_INK": "#000000", "HIGHLIGHT": "#3A342E",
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
    return name


class TypeBook:
    """Resolve platform fonts without assuming a specific OS."""

    def __init__(self, root):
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
            ["PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei",
             "Noto Sans CJK SC", "Source Han Sans SC", "Droid Sans Fallback"],
            self.ui,
        )

    @staticmethod
    def _pick(families, preferred, fallback):
        for name in preferred:
            if name in families:
                return name
        return fallback

    def font(self, size=13, weight="normal", mono=False, cjk=False):
        family = self.mono if mono else (self.cjk if cjk else self.ui)
        return (family, size, weight)


# 4/8 rhythm
S1, S2, S3, S4, S5, S6 = 4, 8, 12, 16, 24, 32
RADIUS_SM = 6      # controls, inputs, buttons
RADIUS_MD = 8
RADIUS_LG = 10     # panels and cards
RADIUS_CARD = 10
RADIUS_PILL = 999

# One type scale; nothing below 11px is allowed in the UI.
FS_MICRO = 11
FS_BODY = 12
FS_ROW = 13
FS_HEADING = 15
FS_TITLE = 20
FS_DISPLAY = 24


def flat_button_kwargs(kind="primary"):
    """Shared button styling, kept here so every control feels related."""
    if kind == "primary":
        return dict(
            fg_color=Palette.INK,
            hover_color=Palette.INK_HOVER,
            text_color=Palette.SURFACE,
            border_width=0,
            corner_radius=RADIUS_SM,
        )
    if kind == "signal":
        return dict(
            fg_color=Palette.SIGNAL,
            hover_color=Palette.SIGNAL_HOVER,
            text_color=Palette.SURFACE,
            border_width=0,
            corner_radius=RADIUS_SM,
        )
    if kind == "secondary":
        return dict(
            fg_color=Palette.SURFACE,
            hover_color=Palette.SURFACE_ALT,
            text_color=Palette.INK,
            border_color=Palette.HAIRLINE_STRONG,
            border_width=1,
            corner_radius=RADIUS_SM,
        )
    if kind == "ghost":
        return dict(
            fg_color="transparent",
            hover_color=Palette.SURFACE_SUNKEN,
            text_color=Palette.INK_SOFT,
            border_width=0,
            corner_radius=RADIUS_SM,
        )
    if kind == "danger":
        return dict(
            fg_color=Palette.DANGER_SOFT,
            hover_color=Palette.DANGER_HOVER,
            text_color=Palette.DANGER,
            border_color="#FDA29B",
            border_width=1,
            corner_radius=RADIUS_SM,
        )
    raise ValueError(kind)
