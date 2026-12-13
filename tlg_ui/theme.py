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
    BG = "#F2F0EA"
    SURFACE = "#FBFAF6"
    SURFACE_ALT = "#F7F4ED"
    SURFACE_SUNKEN = "#ECE8DF"

    # Ink
    INK = "#20221E"
    INK_HOVER = "#34362F"
    INK_SOFT = "#4D5049"
    MUTED = "#7C7F76"
    MUTED_LIGHT = "#A4A69C"

    # Lines
    HAIRLINE = "#DED9CE"
    HAIRLINE_STRONG = "#C8C2B6"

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
    SHADOW = "#D9D3C6"
    SHADOW_1 = "#D4CCBE"
    SHADOW_2 = "#DDD6C8"
    SHADOW_3 = "#E5DFD4"
    HIGHLIGHT = "#FFFFFF"


PALETTES = {
    # Warm rice paper, charcoal ink, vermilion seal. The default.
    "ink": {
        "BG": "#F1F0EC", "SURFACE": "#FFFFFF", "SURFACE_ALT": "#f6f6f3",
        "SURFACE_SUNKEN": "#eeefec", "INK": "#21211f", "INK_HOVER": "#34362F", "INK_SOFT": "#444441",
        "MUTED": "#6d6d68", "MUTED_LIGHT": "#737570",
        "HAIRLINE": "#e5e5e1", "HAIRLINE_STRONG": "#dcded9",
        "SIGNAL": "#d24713", "SIGNAL_HOVER": "#b73b0e", "SIGNAL_SOFT": "#fff2e9",
        "INFO": "#315B63", "INFO_SOFT": "#E7EFF0",
        "SUCCESS": "#3F6B54", "SUCCESS_SOFT": "#E8F0EA",
        "WARNING": "#93602F", "WARNING_SOFT": "#F4EBDD",
        "DANGER": "#9E3B32", "DANGER_HOVER": "#FEE4E2", "DANGER_SOFT": "#F5E5E2",
        "CONSOLE": "#F4F1EA", "CONSOLE_ALT": "#ECE8DF",
        "CONSOLE_TEXT": "#3F423C", "CONSOLE_MUTED": "#5F6259",
        "CONSOLE_LINE": "#D8D1C4", "SHADOW": "#D9D3C6", "SHADOW_1": "#CEC5B6", "SHADOW_2": "#D8D0C1", "SHADOW_3": "#E2DCCF", "HIGHLIGHT": "#FFFFFF",
    },
    # Cool mist, graphite and steel blue. More instrument-panel than paper.
    "frost": {
        "BG": "#EEF1F4", "SURFACE": "#F9FBFD", "SURFACE_ALT": "#F2F6FA",
        "SURFACE_SUNKEN": "#E3E9F0", "INK": "#16202B", "INK_HOVER": "#263644", "INK_SOFT": "#3E4C5A",
        "MUTED": "#5F6F7E", "MUTED_LIGHT": "#81909F",
        "HAIRLINE": "#D3DDE6", "HAIRLINE_STRONG": "#B9C7D4",
        "SIGNAL": "#2F6F8F", "SIGNAL_HOVER": "#245A74", "SIGNAL_SOFT": "#E3EFF5",
        "INFO": "#2B6F8E", "INFO_SOFT": "#E6F1F7",
        "SUCCESS": "#3D7460", "SUCCESS_SOFT": "#E8F2EE",
        "WARNING": "#9A6A2E", "WARNING_SOFT": "#F6EEDF",
        "DANGER": "#A94C46", "DANGER_HOVER": "#FEE4E2", "DANGER_SOFT": "#F7E7E5",
        "CONSOLE": "#F4F8FB", "CONSOLE_ALT": "#E8EFF5",
        "CONSOLE_TEXT": "#33414E", "CONSOLE_MUTED": "#5F6F7E",
        "CONSOLE_LINE": "#CAD6E1", "SHADOW": "#CCD7E1", "SHADOW_1": "#BCCDDB", "SHADOW_2": "#C9D8E5", "SHADOW_3": "#D6E2ED", "HIGHLIGHT": "#FFFFFF",
    },
    # Pale celadon glaze, deep green ink, restrained bronze.
    "celadon": {
        "BG": "#EEF2EC", "SURFACE": "#F9FBF6", "SURFACE_ALT": "#F0F5ED",
        "SURFACE_SUNKEN": "#E1E9DD", "INK": "#1B2B27", "INK_HOVER": "#2E4038", "INK_SOFT": "#42534D",
        "MUTED": "#5F7268", "MUTED_LIGHT": "#82958A",
        "HAIRLINE": "#D2DED4", "HAIRLINE_STRONG": "#B8C9BE",
        "SIGNAL": "#7A5A3A", "SIGNAL_HOVER": "#64462E", "SIGNAL_SOFT": "#F0E8DF",
        "INFO": "#4B6E68", "INFO_SOFT": "#E8F0ED",
        "SUCCESS": "#4A735A", "SUCCESS_SOFT": "#E9F2EC",
        "WARNING": "#946A36", "WARNING_SOFT": "#F4EDE1",
        "DANGER": "#9A4A45", "DANGER_HOVER": "#FEE4E2", "DANGER_SOFT": "#F4E7E4",
        "CONSOLE": "#F3F8F1", "CONSOLE_ALT": "#E5EEE2",
        "CONSOLE_TEXT": "#33453C", "CONSOLE_MUTED": "#5F7268",
        "CONSOLE_LINE": "#C9D8CC", "SHADOW": "#D0DDD4", "SHADOW_1": "#BCCFC2", "SHADOW_2": "#CAD9CE", "SHADOW_3": "#D8E4DA", "HIGHLIGHT": "#FFFFFF",
    },
    # Deep cool navy, ice-blue instrument light. The night half of the
    # day/night pair; deliberately not pure black.
    "midnight": {
        "BG": "#141312", "SURFACE": "#1F1D1B", "SURFACE_ALT": "#2b2c29",
        "SURFACE_SUNKEN": "#30312e", "INK": "#f4f3ef", "INK_HOVER": "#f2f3f0",
        "INK_SOFT": "#d3d3cc", "MUTED": "#aeafa8", "MUTED_LIGHT": "#a1a29e",
        "HAIRLINE": "#363735", "HAIRLINE_STRONG": "#41413d",
        "SIGNAL": "#ff8a5b", "SIGNAL_HOVER": "#ffa57d", "SIGNAL_SOFT": "#412c20",
        "INFO": "#7EC7DA", "INFO_SOFT": "#112D38",
        "SUCCESS": "#7AC6A3", "SUCCESS_SOFT": "#133026",
        "WARNING": "#D8B56B", "WARNING_SOFT": "#312A1A",
        "DANGER": "#E18B86", "DANGER_HOVER": "#7A3331", "DANGER_SOFT": "#351D20",
        "CONSOLE": "#0D171F", "CONSOLE_ALT": "#14232E",
        "CONSOLE_TEXT": "#D6E5EF", "CONSOLE_MUTED": "#93A8B7",
        "CONSOLE_LINE": "#293B49",
        "SHADOW": "#090F14", "SHADOW_1": "#0B131A", "SHADOW_2": "#0F1A23",
        "SHADOW_3": "#14232E", "HIGHLIGHT": "#3C5364",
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
    # The desktop workbench shares the prototype's page and accent colours.
    # BG stays available for users of the original palette and settings API.
    Palette.PAGE = {"ink": "#f7f7f5", "midnight": "#141514"}.get(name, Palette.BG)
    Palette.ACCENT = "#eb5e28"
    Palette.ACTIVE = "#ff895b" if name == "midnight" else "#ce4617"
    Palette.ACTION = "#d24713"
    Palette.ACTION_HOVER = "#b73b0e"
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
RADIUS_SM = 8
RADIUS_MD = 8
RADIUS_LG = 12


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
            border_width=1,
            border_color=Palette.SIGNAL_HOVER,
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
