#!/usr/bin/env python3
"""Rebuild the bundled Kai display face from LXGW WenKai.

The app uses a Kai (楷书) face only for page titles and empty-state headings.
Shipping the full 25 MB font would make the executable unnecessarily large, so
we keep a glyph subset covering every character used by the UI sources.  The
source family is LXGW WenKai Regular (SIL OFL 1.1); its Reserved Font Names are
not used by the derived family name.

Usage:
    python scripts/build_display_font.py --source /path/to/LXGWWenKai-Regular.ttf

Source (v1.530):
    https://github.com/lxgw/LxgwWenKai/releases/download/v1.530/LXGWWenKai-Regular.ttf

The existing assets/fonts/OFL-LXGWWenKai.txt must stay next to the output.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "fonts" / "PulsesKaiDisplay-Regular.ttf"
SOURCE_FAMILY = "LXGW WenKai"
DISPLAY_FAMILY = "Pulses Kai Display"


def collect_characters() -> str:
    chars: set[str] = set(chr(code) for code in range(0x20, 0x7F))
    chars.update("　、。，；：？！“”‘’（）《》【】—…·")
    files = sorted((ROOT / "tlg_ui").glob("*.py"))
    files += [ROOT / "ntlg_lootgen.py", ROOT / "pulses_loom.py"]
    for path in files:
        chars.update(path.read_text(encoding="utf-8"))
    return "".join(sorted(chars))


def rename_font(font) -> None:
    updates = {
        1: DISPLAY_FAMILY,
        2: "Regular",
        3: f"{DISPLAY_FAMILY} Regular",
        4: f"{DISPLAY_FAMILY} Regular",
        6: "PulsesKaiDisplay-Regular",
        16: DISPLAY_FAMILY,
        17: "Regular",
    }
    for record in list(font["name"].names):
        value = updates.get(record.nameID)
        if value is not None:
            font["name"].setName(
                value, record.nameID, record.platformID, record.platEncID, record.langID
            )


def build(source: Path, output: Path) -> None:
    try:
        from fontTools.subset import Options, Subsetter
        from fontTools.ttLib import TTFont
    except ImportError as exc:  # pragma: no cover - developer-only tool
        raise SystemExit(
            "fontTools is required: python -m pip install fonttools"
        ) from exc

    font = TTFont(str(source))
    source_name = ""
    for record in font["name"].names:
        if record.nameID == 1:
            source_name = record.toUnicode()
            break
    if not any(tag in source_name for tag in (SOURCE_FAMILY, "霞鶩文楷", "霞鹜文楷")):
        raise SystemExit(
            f"Unexpected source family {source_name!r}; expected {SOURCE_FAMILY!r}"
        )

    chars = collect_characters()
    options = Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.notdef_outline = True
    options.recommended_glyphs = True
    options.glyph_names = False
    options.drop_tables += ["DSIG"]
    subsetter = Subsetter(options=options)
    subsetter.populate(text=chars)
    subsetter.subset(font)
    rename_font(font)

    output.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(output))
    cmap = set()
    for table in font["cmap"].tables:
        cmap.update(table.cmap.keys())
    used = {ord(char) for char in chars if ord(char) > 0x7F}
    missing = sorted(chr(code) for code in used if code not in cmap)
    print(f"source: {source}")
    print(f"output: {output} ({output.stat().st_size:,} bytes)")
    print(f"requested characters: {len(chars)}; glyphs in cmap: {len(cmap)}")
    if missing:
        print(f"not in source font (expected for pictographs): {''.join(missing)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        default=os.environ.get("LXGW_WENKAI_SOURCE"),
        help="LXGWWenKai-Regular.ttf from the pinned release",
    )
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args()
    if not args.source:
        parser.error(
            "pass --source /path/to/LXGWWenKai-Regular.ttf (or set LXGW_WENKAI_SOURCE)"
        )
    source = Path(args.source).expanduser().resolve()
    if not source.is_file():
        parser.error(f"source font not found: {source}")
    build(source, Path(args.output).expanduser().resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
