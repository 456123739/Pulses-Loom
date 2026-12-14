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
DISPLAY=:98 .venv/bin/python tests/run_all.py     # 19 项回归
.venv/bin/python ntlg_lootgen.py                  # 直接跑 GUI
```

## 改 UI 的注意事项

1. 先读 `docs/audit/UI_REDESIGN.md`。
2. 面板不要加描边，也不要叠硬阴影框；用 `TechCard` / `Shadow`。
3. 字号不要低于 11px，等宽字体不要用于中文或标题。
4. `SectionHeader` / `MetricCard` 签名改动必须同步 `modern_gui.py` 的调用处。
5. 新增主题 token 必须四套 palette 都有。
6. 问题页按类别分框，类别定义集中在 `tlg_ui/issues.py` 的 `CATEGORIES`，框体布局在
   `tlg_ui/issue_board.py`；不要在 `modern_gui.py` 里另写一套颜色表。条目使用 `wrap="none"`，
   必须保留独立横向/纵向滚动条；不要为了“省空间”改成换行。
7. 重复枪包弹窗在 `tlg_ui/duplicate_dialog.py`，它只返回决定，真正执行在
   `LootService.resolve_duplicate_decisions()`：那里会**重新检测**重复，任何已不再重复的文件都不会被删除，
   最后从磁盘重新取包列表。弹窗里“不是重复 / 忽略 / 删除”的语义不要改。
8. 生成不得缓存枪包：`LootService.scan/generate/generate_detailed` 的 `packages` 只用于本轮筛选后的列表，
   每轮仍会重新打开并读取 zip/文件夹内容（见 `tests/duplicate_decision_contract.py`）。
