# Bundled display font

`PulsesKaiDisplay-Regular.ttf` is a glyph subset of **LXGW WenKai Regular
v1.530** (SIL Open Font License 1.1), renamed to **Pulses Kai Display**.

It is used only for large display headings and empty-state titles (page
titles, "运行日志", "问题", "设置", "TaCZ 战利品生成器"). Body copy, controls,
gun IDs and numbers keep the UI sans / monospace faces. The display face is not
a body-text substitution.

- Source: <https://github.com/lxgw/LxgwWenKai/releases/tag/v1.530>  
  `LXGWWenKai-Regular.ttf` (25.9 MB, not committed)
- License: [OFL-LXGWWenKai.txt](OFL-LXGWWenKai.txt), SIL OFL 1.1
- The original copyright notice and license text are retained. The LXGW
  Reserved Font Names ("霞鹜", "霞鶩", "落霞孤鹜", "落霞孤鶩", "LXGW") are not
  used by the derived family name.
- The subset covers every non-pictograph character used by the UI sources
  (`tlg_ui/*.py`, `ntlg_lootgen.py`, `pulses_loom.py`) plus ASCII punctuation.

Rebuild (requires `fonttools`):

```bash
python scripts/build_display_font.py \
  --source /path/to/LXGWWenKai-Regular.ttf
```

When the UI adds new display text (a new page title or empty-state heading),
rerun the script so those glyphs are in the subset. Missing glyphs fall back to
the system CJK face at runtime; they do not crash the UI.
