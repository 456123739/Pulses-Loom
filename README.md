# Pulses Loom · TaCZ 战利品表工作台

> 由 **Pulses0 Studio** 出品  
> 版本：**v1.2.3**（由 NTLG Public v6.0.6 升级并更名；v1.2.2 / v1.2.1 / v1.2.0 / v1.1.0 / v1.0.0 为历史稳定版）  
> 发布页：[GitHub Releases · v1.2.3](https://github.com/456123739/Pulses-Loom/releases/tag/v1.2.3)

Pulses Loom 把 TaCZ（永恒枪械工坊：零）枪包扫描成**可直接被 Minecraft 1.20.1 加载**的战利品表数据包：枪械主表、按枪种附表、配件副表与近战武器表。

界面已从 Tkinter 迁移到 **CustomTkinter 6.0.0**，保留 v6 的扫描、分类、黑名单、重复检测和输出格式；所有处理仍然在本机完成。

## v1.2.3 更新

- 新增测试专用 UI 探针（`PULSES_LOOM_UI_TEST=1` 时写出 `ui_probe.json`），Windows 自动化改为按真实控件坐标点击并断言页面状态。
- Windows 证据现在会校验设置页确实打开、能返回工作台，以及生成产物 15 个。

## v1.2.2 更新

- 修复页头 logo 被压进方框导致的变形与不可辨识，改为按原比例显示品牌 mark（明/暗两版）。
- 设置页改为居中单列表单：标签在左、控制在右，控件不再漂浮到页面中间。
- 指标卡底部强调线统一为中性色，红色只留给主操作。
- 侧边栏品牌块与「PL」占位改为统一的浅底描边方块，去掉重复字样。

## v1.2.1 更新

- 修复：切换明暗主题后工作区、黑名单与已完成统计不再丢失。
- 修复：设置页手输的黑名单路径立即生效并持久化。
- 修复：主表/近战表写入失败不再被报告为成功。
- 加强：Windows 实机测试会校验真实生成的 15 个产物。

## v1.4.4 更新

- 修复 Windows 顶层弹窗构造期间的自动化竞态；Windows CI 新增重复包决策与问题分框的原生 Tk 验证。
- **重复枪包可逐个决定**：发现重复后弹出与工作台同风格的清单，每个副本可选「不是重复 / 忽略 / 删除」，
  顶部可统一处理；默认忽略，删除先移入回收站且确认消失才开始扫描。
- 检测到重复时自动在资源管理器中选中第一个副本；每行还有「定位」按钮。所有决定生效前会重新检测，
  已不再重复的文件绝不会被删除。
- **问题页按类别分框**：每种问题一个独立框（黑名单、缺少贴图、类型缺失、弹药缺失/异常、开火模式、近战黑名单、
  重复枪包、补充包），每框独立滚动、条目单行不换行；字号 14，抽屉加宽到 560。
- **不缓存枪包**：重复检测、包列表、扫描内容每轮都从当前磁盘重新读取。

## v1.2.0 更新

- 新增侧边栏「设置」独立页面，集中管理外观、线程、黑名单、lrtactical 等不常改配置。
- 新增 **Midnight 冷夜**深色双色调与自动跟随系统昼夜模式；工作台/设置页弹性滑入切换。
- Windows CI 真实鼠标拖动、点击与高频截图自动化验证；证据见 `docs/audit/WINDOWS_UI.md` 与 `audit/windows-ui-v1.2-*.png`。

## v1.1.0 更新

- 新增 UI 无关的 `tlg.service.LootService` 与 `tlg.domain` 纯规则层；
- GUI 工作区、枪包枚举、重复包、生成主路径统一走服务；
- 新增本地 HTTP API（工作区/扫描/任务/取消）与契约测试；
- 新增「枪包清单」只读预检页；
- 保持 v1.0.0 的游戏输出契约。

## v1.0.0 更新

### 1. 全新工作台 UI

- 明亮、克制的「层叠纸 + 冷色仪器」视觉；不使用纯黑大底。
- 三套白昼配色：**Ink 水墨**（默认）、**Frost 霜银**、**Celadon 青瓷**；新增 **Midnight 冷夜**深色配色，并支持自动跟随系统昼夜。
- 侧边栏「设置」页集中管理外观、线程、黑名单、lrtactical 等不常改配置；工作台与设置页通过弹性滑入切换。
- 抬升卡片、可按主按钮、凹槽式输入、分段选择、toast、数字递增等细节。
- 主操作「开始生成」固定在首屏「目标与输出」卡片；外观与不常改的配置集中在侧边栏「设置」页，完整控制台按需打开。
- 日志/问题双视图；最近活动保留在首屏，完整控制台按需打开。
- 新增「枪包清单」页：列出 ZIP/文件夹/默认包，支持只读扫描预检（不写文件）。

### 2. 后端服务与本地 API

- 新增 `tlg/` 后端包：`LootService` 是 UI/API/测试共用的应用门面；`tlg.domain` 承载纯 catalog/parsing/blacklist/loot 规则；`tlg.api.server` 提供只监听本机的标准库 HTTP API。
- 桌面 UI 的工作区、存档/数据包、枪包枚举、输出路径和生成主路径已通过服务访问；旧 v6 控制器保留为兼容回退。
- API 支持工作区、存档/数据包、枪包扫描、重复包候选、生成任务与取消；详细说明见 `docs/api/README.md`。
- 启动：`python pulses_loom.py --serve --port 8765 --token dev-token`

### 3. 行为保持不变

- 输出路径、文件名、`pack.mcmeta` 的 `pack_format=15`、NBT 字段、权重、`rolls` 与 v6 一致。
- `--headless` 旧参数保留；`ntlg_lootgen.py` 仍可作为兼容入口。
- v5/v6 回归、CLI 快/慢路径、GUI 全流程、真实 Valorant 枪包测试均通过。

### 4. 产品改名

- 产品名：**Pulses Loom**
- 出品：**Pulses0 Studio**
- v1.0.0 版本号重置；旧版本历史完整保留在 `CHANGELOG.md`。
- 新入口：`pulses_loom.py`；旧入口 `ntlg_lootgen.py` 继续可用。

## 运行

### 源码运行

```bash
python pulses_loom.py
# 或旧入口
python ntlg_lootgen.py
```

程序按运行目录查找：

```
<程序目录>/
├── saves/
├── tacz/
└── mods/
```

在「目标与输出」中点击「浏览」，选择包含 `saves/` 和 `tacz/` 的整合包根目录。
选好存档、数据包和生成内容后，点击「开始生成」会将战利品表写入所选数据包。
完成后可直接打开输出目录，或在「运行日志」查看详情。

如需先检查配置，按 `Ctrl+S` 打开「保存草稿」，点击「预览配置」可另存为 JSON。
草稿存放在设置文件旁的 `pulses_loom_drafts.json` 中，载入草稿不会自动生成。

### 无界面模式

```bash
python pulses_loom.py --headless \
  --source <整合包>/tacz \
  --save Summit --datapack nrg_maincontrol \
  [--saves-root <自定义 saves>] [--threads 4] \
  [--blacklist 黑名单.txt] [--no-lrtactical] \
  [--report report.json] [--quiet]
```

## 构建

Windows：

```bat
build_exe.bat
```

Linux/macOS：

```bash
./build_exe.sh
```

产物：

- Windows：`dist/Pulses-Loom.exe`（单文件、无控制台）
- 绿色版：GitHub Actions 的 `Pulses-Loom-windows` 产物；解压后直接运行，不写注册表、不依赖 Python。发布页同样提供 `Pulses-Loom.exe`。
- Linux/macOS：`dist/Pulses-Loom`

构建会使用 `Pulses-Loom.spec`，自动收集 `vendor/customtkinter` 的 assets。

## 主题

启动时通过环境变量切换：

```bash
PULSES_LOOM_THEME=ink       # 水墨纸（默认）
PULSES_LOOM_THEME=frost     # 霜银冷色
PULSES_LOOM_THEME=celadon   # 青瓷
```

三套主题使用同一布局与业务逻辑，可对比截图见 `docs/audit/UI_VARIANTS.md`。

## 测试

```bash
python tests/make_fixture.py
python tests/run_regression.py       # v5/v6 回归
python tests/dup_repro.py            # 重复检测
python tests/baseline/check_baseline.py
DISPLAY=:99 python tests/verify_all.py

# 统一入口
python tests/run_all.py
```

`tests/real_pack_smoke.py` 会使用工作区中的真实 Valorant 枪包做可选冒烟测试；路径不存在时跳过。

## 目录

```
pulses_loom.py           # 新入口
ntlg_lootgen.py          # v6 业务核心 + 兼容入口
tlg_ui/                  # CustomTkinter 工作台
vendor/                  # customtkinter/darkdetect/packaging（离线）
tests/                   # 回归、基线、GUI、真实枪包
docs/                    # 审计、架构、计划、UI 纲要
audit/                   # 审计产物与截图
Pulses-Loom.spec         # 新打包配置
NTLG-v6.spec             # v6 旧打包配置（保留）
```

## 文档

- [现状审计](docs/audit/AUDIT.md)
- [UI 三版本对比](docs/audit/UI_VARIANTS.md)
- [行为契约](docs/architecture/BEHAVIOR_CONTRACT.md)
- [目标架构](docs/architecture/TARGET_ARCHITECTURE.md)
- [UI/UX 纲要](docs/architecture/UI_UX_BRIEF.md)
- [升级路线图](docs/plan/UPGRADE_ROADMAP.md)

## 致谢与许可

- 原始 NTLG Public v5/v6：NimShade & DeepSeek
- Pulses Loom 升级：Pulses0 Studio
- CustomTkinter：Tom Schimansky，MIT License；vendor 许可证见 `vendor/licenses/`

本仓库当前未附项目实施许可证；再分发前请确认授权。
