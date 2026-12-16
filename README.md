# Pulses Loom · TaCZ 战利品表工作台

> 由 **Pulses0 Studio** 出品
> 版本：**v1.5.0**（由 NTLG Public v6.0.6 升级并更名；v1.4.4 / v1.4.0 / v1.2.x / v1.1.0 / v1.0.0 为历史稳定版）
> 发布页：[GitHub Releases · v1.5.0](https://github.com/456123739/Pulses-Loom/releases/tag/v1.5.0)

Pulses Loom 把 TaCZ（永恒枪械工坊：零）枪包扫描成**可直接被 Minecraft 1.20.1 加载**的战利品表数据包：枪械主表、按枪种附表、配件副表与近战武器表。

界面已从 Tkinter 迁移到 **CustomTkinter 6.0.0**，保留 v6 的扫描、分类、黑名单、重复检测和输出格式；所有处理仍然在本机完成。

从 v1.5.0 起，「运行日志」与「问题」都是顶部导航的一级页面，不再是抽屉或标签页。

## v1.5.0 更新

- **运行日志、问题各自成页**：顶部导航直接进入「运行日志」「问题」。日志页是独立的圆角控制台面板：按级别着色、时间戳弱化、阶段行加粗，并支持与「导出 / 清空」配套的逐条查看；问题页是一整页按类别组织的卡片。
- **展示字体从行楷改为楷书**：页面标题与空状态使用随包的楷书子集（LXGW WenKai，SIL OFL 1.1），正文、控件、枪械 ID 仍使用界面无衬线与等宽字体；用户机器不安装楷体也能保持一致。
- **问题页布局自适应**：不超过 4 类且有足够高度时，2 列等高卡片同屏；类别更多、窗口更窄或更矮时改为单列并由页面整体滚动。卡片按内容需要显示滚动条，条目始终单行不换行，长枪械 ID 可横向滚动。
- 重新审查日志/问题两级页头、计数胶囊、空状态与深浅色主题；修复 860px 宽度下旧列权重导致卡片变成半宽的问题，以及问题卡片滚动条自动隐藏时的回调递归问题。
- 测试增至 20 项；新增展示字体加载契约与窄屏/矮窗回归；Windows 自动化用真实鼠标点击「运行日志」「问题」并保存截图，Windows Tk 下也验证随包字体能被注册。

## v1.4.4 更新

- **重复枪包可逐个决定**：「不是重复 / 忽略 / 删除」三选一，顶部支持统一处理；删除先移入回收站，并确认文件消失后再开始扫描。检测到重复时会自动在资源管理器中选中第一个副本。
- 所有决定生效前重新检测重复，已不再重复的文件绝不会被删除；问题按类别分框，并可定位具体文件。
- 不缓存枪包：重复检测、包列表与扫描内容每轮从当前磁盘重新读取。

更早版本（v1.4.3、v1.4.0、v1.2.x、v1.1.0、v1.0.0）的细节见 [CHANGELOG.md](CHANGELOG.md)。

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
`tests/issue_board_smoke.py` 覆盖问题页 2 列 / 单列 / 外层滚动与滚动条按需显示；
`tests/display_font_contract.py` 验证随包楷书在 Linux fontconfig 与 Windows `AddFontResourceExW` 路径下注册成功。

## 目录

```
pulses_loom.py           # 新入口
ntlg_lootgen.py          # v6 业务核心 + 兼容入口
tlg_ui/                  # CustomTkinter 工作台
tlg_ui/fonts.py          # 随包楷书展示字体注册
assets/fonts/            # Pulses Kai Display 子集与 OFL 许可证
scripts/                 # 字体子集重建、审计快照
vendor/                  # customtkinter/darkdetect/packaging（离线）
tests/                   # 回归、基线、GUI、真实枪包
docs/                    # 审计、架构、计划、UI 纲要
audit/                   # 审计产物与截图
Pulses-Loom.spec         # 新打包配置
NTLG-v6.spec             # v6 旧打包配置（保留）
```

## 文档

- [现状审计](docs/audit/AUDIT.md)
- [Windows 实机 UI 证据](docs/audit/WINDOWS_UI.md)
- [展示字体与许可](assets/fonts/README.md)
- [UI 三版本对比](docs/audit/UI_VARIANTS.md)
- [行为契约](docs/architecture/BEHAVIOR_CONTRACT.md)
- [目标架构](docs/architecture/TARGET_ARCHITECTURE.md)
- [UI/UX 纲要](docs/architecture/UI_UX_BRIEF.md)
- [升级路线图](docs/plan/UPGRADE_ROADMAP.md)

## 致谢与许可

- 原始 NTLG Public v5/v6：NimShade & DeepSeek
- Pulses Loom 升级：Pulses0 Studio
- CustomTkinter：Tom Schimansky，MIT License；vendor 许可证见 `vendor/licenses/`
- 展示字体 **Pulses Kai Display**：LXGW WenKai v1.530 的子集（SIL OFL 1.1），见 `assets/fonts/README.md` 与 `assets/fonts/OFL-LXGWWenKai.txt`。

本仓库当前未附项目实施许可证；再分发前请确认授权。
