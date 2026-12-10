# ADR-0001：桌面 UI 库选型（CustomTkinter）

- 状态：已采用（2026-12-10 用户确认）
- 决策者：TLG 升级项目

## 背景

现有 UI 是 Tkinter/ttk：

- 900×700 固定窗口，布局拥挤；
- emoji 作为结构图标，跨平台渲染不一致；
- 没有设计 token、主题、组件复用；
- GUI 与业务逻辑强耦合，不能独立测试；
- 新增页面/功能会继续扩大单文件。

用户明确要求：**UI 库换用 customtkinter**，保持 Windows 绿色 exe 与离线可用；整体克制、极简、明亮、黑白为主，允许少量颜色，有硬科幻/水墨感；控件需要有立体层次，但不能杂乱、虚浮。

## 决策

采用 **CustomTkinter 6.0.0**（从工作区 `pulses_easier/.venv`  vendor 到 `TLG/vendor/customtkinter`，附 darkdetect/packaging），并配套：

- `tlg_ui/theme.py`：三套语义 token（Ink / Frost / Celadon），支持 `TLG_THEME` 选择；
- `tlg_ui/components.py`：抬升卡片、三态主按钮、抽屉、toast、分段选择、计数器；
- `tlg_ui/modern_gui.py`：现代工作台，替代旧 Tk 布局；
- `ntlg_lootgen.py` 保留旧 `_LegacyLootTableGeneratorGUI` 作为业务控制器/回退。

暂不采用 React/Web 前端作为默认桌面壳。前后端分离通过 **UI（CustomTkinter）→ `tlg.service.LootService` → 本地 API/应用层 → 领域逻辑** 的分层实现；`tlg.api.server` 已提供可独立测试的本地 HTTP 边界，React/pywebview 是后续可选第二客户端。

## 理由

1. **用户指定**，且 customtkinter 基于 Tk，现有 Python 代码、PyInstaller、Windows 绿色包可直接复用。
2. **离线/单运行时**：不需要 Node/WebView，打包体积和故障面更小。
3. **快速达到可用**：现有业务函数无需重写；UI 可独立替换。
4. **可控的视觉**：圆角、主题 token、字体、聚焦/悬停状态足够做克制的高级感。
5. **迁移风险低**：旧 Tk 控件保留，基线测试可验证输出不变。

## 备选方案

| 方案 | 优点 | 缺点 | 结论 |
| --- | --- | --- | --- |
| Tkinter/ttk | 零依赖、最稳 | 视觉老旧、控件能力弱 | 仅保留旧版回退 |
| PySide6/Qt | 原生桌面、强控件 | 包体大、学习成本、迁移工作量大 | 备选 |
| React + WebView/Electron | Web 生态、页面化 | 双运行时、打包复杂、用户要求 CTk | 暂不选 |
| CustomTkinter | 现代外观、Python 单运行时、改造成本低 | 无原生模糊/多层阴影，需要自建组件 | **采用** |

## 后果

- 需要 vendor 依赖并更新 PyInstaller spec（`customtkinter` assets/hook）。
- 3D 效果必须用实色层叠/边缘光实现，不能用 CSS blur；已封装 `TechCard` / `RaisedButton`。
- 主题切换目前为启动时 `TLG_THEME`；运行中切换留待后续。
- 旧 Tk GUI 保留一个版本，作为无 customtkinter 环境的回退与 A/B 对照。
