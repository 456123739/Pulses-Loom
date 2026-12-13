# 变更记录

## 未发布

### 行为
- **类型缺失的枪械不再进战利品表**：索引里没有可用类型的枪（`gun_type is None`）现在在解析阶段就跳过，
  并在错误列表固定记一条「类型数据缺失」，不再依赖下游分支。v5/v6 差分测试同步编码了这条规则：
  它必须彻底不出现，出现即失败。
- 这类枪的统计口径从"提取 N 个 / 无有效类型 1"改为"已跳过（类型缺失）N 个"，避免看起来像被收录。
- 跳过检查提前到弹药/开火模式正则扫描之前，省掉对这类枪的无用解析。

## Pulses Loom v1.4.0（合并社区 UI）

### UI（A 方案：保留新设计，换掉底座）
- 采用 PR #1 的工作台设计：顶部导航（图标+下划线）、页面标题+主操作、卡片图标标题、昼夜场景状态卡、像素图标系统。
- 底层换回本项目组件层：无描边面板 + 真实双层软阴影（ambient/key，单一光源）、统一左脊线、11px 字号下限。
- 分区控件改为自绘 `Segmented`（vendor 版选中态不可读且忽略宽度）。
- 设置页重做：标签列 208px + 控件紧邻（原先每行右侧约 618px 空档），宽窗口两列排布，780 高内三张卡全部可见。
- 输入控件统一填充样式（此前下拉框带描边、设置输入框无描边）。
- 新增键盘焦点环（vendor CTkButton 无 FocusIn 处理，键盘用户看不到焦点）。
- 首次运行：主操作变成「先选择整合包目录」橙色 CTA，状态卡直接说明缺 `saves/`。
- 文案：去掉 `THREADS / 线程` 这类等宽中英双写；`Irtactical` 正名为 `LRTactical`；最近活动不再显示过期的“等待选择整合包目录”。

### 设计令牌
- 品牌统一为一套橙色：`ACTION #C74311`（白字 4.95:1，原先 `#D24713` 是 4.49:1）、`ACCENT #EB5E28`。
- `PAGE/ACCENT/ACTIVE/ACTION` 从 `apply_theme()` 的硬编码旁路改为四套 palette 的一等公民；`PAGE` 随 `BG` 同步，修复深色下页面仍用浅色底的问题。
- 补回 `SURFACE_SOFT / DIVIDER / SHADOW_INK`；新增 `SCENE_*`（场景文本色）与 `SWITCH_OFF / FOCUS`。
- 深色主题：面板加 1px hairline（近黑底上阴影只有约 1.06:1，读不出层次）。

### 复审修正
- 键盘可达性：所有按钮/输入框/分段控件进入 Tab 链，关闭的抽屉与离屏设置页退出 Tab 链，焦点 1px 描边。
- 一套卡片系统（工作台改用 TechCard）；分隔线由 0 像素变为真实绘制（浅 4587 / 深 9102 px）。
- 状态不只靠颜色：分段选中加描边、页头统一下划线、OFF 轨道 3.09:1、禁用开关 40% 橙。
- 主按钮 `ON_ACTION` 令牌：白字 4.95:1；深色 ACTION 4.75:1、hover 5.44:1。
- 首次运行：独占 CTA、真实空状态、开始按钮按"表已选 + 有存档 + 非创建态"门控。
- 「最近活动」换成「将写入」输出预览（四个文件 + 勾选状态）。
- DPI：像素图整数倍缩放、设置页断点按逻辑像素、最小窗口 860×600。
- 删除死代码：MetricCard/SoftSwitch/ToggleRow/vertical_rule、重复 `_settings_row`、无调用者的高级设置抽屉。

### 保留自社区贡献
- `tlg_ui/drafts.py` 草稿箱：原子写、严格校验、导出不含绝对路径。
- `tlg_ui/workbench.py` 图标/开关/场景状态卡（颜色改为令牌驱动）。
- 测试：新增草稿契约；冒烟断言“全不选不能开始”；每个测试独立 settings 文件。

## 未发布（后端服务 Phase 1）

- 新增 `tlg.service.LootService`：UI 无关的工作区/存档/扫描/生成门面。
- 新增 `tlg.domain`：catalog（枪种/配件/rolls）、parsing（JSON/弹药/开火模式）、blacklist、loot、duplicates 纯函数。
- 现代 UI 生成主路径改走 `LootService.generate_detailed`，旧控制器保留回退。
- 新增 `tlg.api.server`：标准库本地 HTTP API（health/workspace/saves/packs/jobs/cancel），只监听 127.0.0.1，Bearer token + Host 校验。
- 新增 `tests/service_contract.py`、`tests/api_contract.py`，并接入 `tests/run_all.py`。
- 新增「枪包清单」抽屉页：工作区枪包列表 + 只读扫描预检；与生成任务互斥。
- 现代 UI 的工作区读路径改为通过 `LootService`；旧 `ntlg_lootgen.py` 生成逻辑保留为兼容实现。
- 该阶段不改变游戏输出；`tests/run_all.py` 全绿。

## Pulses Loom v1.0.0 (2026-12-10)

### 产品
- 软件更名为 **Pulses Loom**，由 **Pulses0 Studio** 出品；因升级重置版本号为 v1.0.0。
- 新入口 `pulses_loom.py`；`ntlg_lootgen.py` 保留为兼容入口与 v6 业务核心。
- 新打包配置 `Pulses-Loom.spec`；`NTLG-v6.spec` 仅保留用于旧版对照。

### UI
- Tkinter/ttk → **CustomTkinter 6.0.0**（vendored，离线可用）。
- 新工作台：首屏「目标与输出」大号主按钮、内容开关、运行状态、最近活动。
- 抬升卡片（三层短阴影）、可按主按钮、凹槽输入、分段选择、toast、数字递增。
- 高级设置与完整控制台改为右侧抽屉；主界面不显示日志墙。
- 三套主题：Ink / Frost / Celadon，通过 `PULSES_LOOM_THEME`（兼容 `TLG_THEME`） 切换。
- 启动时 NRG 适配改为非阻塞提示；NRG 变为带说明的预设行。
- 真实枪包 GUI 冒烟：Valorant 枪包 10 枪 / 4 配件，输出与 CLI 一致。

### 保持
- v6 输出路径、JSON 结构、NBT、权重、rolls、`pack_format=15` 不变（`pack.mcmeta` 仅更新产品描述）。
- 旧 CLI 参数、v5/v6 回归、重复检测、黑名单语义不变。
- 不自动删除重复包（新 UI 安全模式只提示）。

### 测试
- `tests/run_all.py` 统一回归 + 基线 + GUI + 真实枪包冒烟。
- `tests/baseline/check_baseline.py`：15 个产物 + `pack.mcmeta` 的 v1.0.0 语义基线。
- 三套主题截图：`docs/audit/UI_VARIANTS.md`。
- 黑盒审查后的修复：Toast 文字越界、无存档首次启动选择目录、停止取消未开始批次、进度回退、选中 hover 颜色、重复包“主包”暗示、完成态“打开输出目录”。

### 发布
- Windows / Linux 单文件绿色版由 GitHub Actions 构建；发布页：<https://github.com/456123739/Pulses-Loom/releases/tag/v1.0.0>。

## v6.0.6 (2026-12-06)

### 修复
- **重复枪包误判**：旧逻辑把 `data/<任意名字>/` 都当作命名空间，并且只比较文件路径列表。
  两个毫无关系的枪包只要都带同样的 `data/lrtactical/index/melee/*.json`，就会被判成“主包 + 副本”；
  `desktop.ini`、`Thumbs.db`、`.DS_Store` 这类杂项文件也会造出假命名空间。
  现在：
  * 只用**枪械命名空间**（含 `index/guns/` 或 `data/guns/`）作为包身份，`lrtactical`/`tacz`/
    `minecraft`/`forge` 等共享命名空间直接排除；
  * 先比路径列表，**只有路径完全一致时才读文件算 sha256**，内容不同即为“结构不同的补充包”，不再算重复；
  * 杂项文件（desktop.ini / Thumbs.db / .DS_Store）在比较时忽略；
  * 补充包列表恢复 v5 语义：仅列出“与别人共享命名空间但结构/内容不同”的包。


## v6 (2026-11-30)

### 新增
- 支持 TaCZ 1.2.0+ 的 `dmr`（射手步枪 / Marksman Rifle）枪种：`GUN_TYPES`、`TYPE_MAPPING`、
  以及产物 `firearms_loot_expansion/loot_tables/dmr.json`。
- 无界面模式 `--headless`：批量处理、CI/自动化、回归测试共用同一套核心逻辑。
- `--report` 输出机器可读统计；`--legacy-extract` 可回退 v5 的解压流程。

### 优化
- zip 枪包直接在内存解析，不再全量解压到磁盘。
- 枪包扫描由 4 次目录遍历合并为 1 次。
- JSON 解析优先走标准解析器，仅在失败时去注释重试。
- 黑名单匹配改为预编译索引（O(1) 精确命中 + 前缀通配）。
- 并行结果按提交顺序合并，输出可复现。

### 保持
- 产物路径、`pack.mcmeta`、JSON 结构、条目 NBT、各表 `rolls` 完全不变。
- 黑名单语义（精确 / `ns:*` / `!` 反选）、重复包检测、回收站删除、lrtactical 适配不变。
- GUI 布局、日志文案不变（仅版本号）。

## v5
- 精确到文件的重复校验、点击「否」按正常录入、点击「是」删除到回收站、黑名单支持近战/投掷物、
  900x700 窗口、lrtactical 适配（默认开启）。
