# 交接说明

## 仓库与资源

- 源码：https://github.com/456123739/Pulses-Loom （公开）
- 品牌资源 **全部在版本库里**，路径 `assets/`：
  - `pulses-loom-logo.png` / `pulses-loom-cover.png`：完整 lockup
  - `pulses-loom-mark-h28|h56|h112[-light].png`：页头标记，按高度命名；`-light` 是给深色主题用的浅色版
  - `pulses-loom-symbol-*.png`、`pulses-loom-{32,48,64,128,256}.png`：方形图标
  - `pulses-loom.ico`：Windows 图标（PyInstaller 用）
  - 说明见 `assets/README.md`
- UI 截图证据在 `audit/`，重设计规则见 `docs/audit/UI_REDESIGN.md`。
- 构建产物不进 Git：`delivery/` 被忽略，exe 走 GitHub Release（CI 构建）。

## 本地开发

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DISPLAY=:98 .venv/bin/python tests/run_all.py     # 13 项回归
.venv/bin/python ntlg_lootgen.py                  # 直接跑 GUI
```

## 改 UI 的注意事项

1. 先读 `docs/audit/UI_REDESIGN.md`。
2. 面板不要加描边，也不要叠硬阴影框；用 `TechCard` / `Shadow`。
3. 字号不要低于 11px，等宽字体不要用于中文或标题。
4. `SectionHeader` / `MetricCard` 签名改动必须同步 `modern_gui.py` 的调用处。
5. 新增主题 token 必须四套 palette 都有。
