# Pulses Loom v1.0.0 功能与业务完整性审查

- 审查对象：`/home/admin/NS/TLG`，Pulses Loom v1.0.0（由 NTLG Public v6.0.6 升级更名）
- 审查角色：资深 QA / 老用户，黑盒功能与业务完整性
- 审查环境：Linux，Python 3.11.2，Tk 8.6，`DISPLAY=:98`（Xvfb 1280×800）
- 审查边界：不修改源码/资源；不删除任何真实枪包/存档；手工测试输出写入 `/tmp/pl_*` 临时目录。`tests/run_all.py` 会按既有测试逻辑重建仓库内 `tests/fixture/` 与 `tests/e2e_dup/`，未触碰 `saves/`、`tacz/` 真实数据
- 对照文档：`README.md`、`docs/architecture/BEHAVIOR_CONTRACT.md`、`CHANGELOG.md`、`Pulses-Loom.spec`、`.github/workflows/build.yml`
- 最新工作区测试：`tests/run_all.py` 全部 PASS；`tests/real_pack_smoke.py` PASS

---

## 一、结论（5 条）

1. **核心输出契约通过，未发现游戏可见的数据回退。** 15 个 v6.0.6 语义基线全部一致；真实 Valorant 枪包经 GUI 与 CLI 分别生成的 9 个文件内容逐项相同；输出路径、`tacz_gun.json`、类型附表、配件附表、`melee.json`、NBT 引号风格、权重和 `rolls` 均保持契约。
2. **旧功能主路径基本完整可用。** 存档/数据包选择、新建数据包、NRG 适配、四类生成开关、线程 2/4/6/8、黑名单浏览/重置、lrtactical、完成后打开主表、开始、统计、最近活动、日志/问题双控制台、空/错误/禁用状态均实测可用。
3. **P1：停止按钮没有实现“当前包后停止”。** 点击后仍会等全部枪包扫描/解析完成，才在生成阶段前退出；界面却提示“将在当前包处理完后停止”。长枪包场景下停止近乎无效，这是本次最需要闭环的功能问题（v6 已知 H-05 遗留）。
4. **进度包计数已不是常量 0，但并发高时可能回退。** 专项验证中 1 个 zip + 1 个文件夹包显示 `0/3 → 1/3 → 3/3`；7 包显示 `0/7 → 1/7 → 3/7 → 4/7 → 5/7 → 7/7`，最终均为 N/N。但 16 包 / 8 线程的事件模型会出现 `15/16 → 1/16`、`16/16 → 7/16` 的回退，属 P2。
5. **交付判断：核心业务可作为候选版；不建议直接作为正式版发布。** 无 P0（无崩溃、无数据丢失、无自动删除），但 P1 停止行为与提示不一致；修复 P1-01 后，P2 可随补丁处理或在发布说明中明确。

---

## 二、问题表（P0 / P1 / P2）

### P0

无。未发现崩溃、输出污染、真实枪包/存档被删除或越权写入。重复包场景只提示并保留全部文件。

### P1

| 编号 | 级别 | 问题 | 结论 |
|---|---|---|---|
| P1-01 | P1 | “停止”只设置标志，不取消当前并行批次；提示“当前包后停止”与实际不符 | 需修复；长任务用户无法及时停止 |

#### P1-01 停止按钮不停止当前批次

**复现步骤**

1. 在临时目录准备 3 个枪包（1 个 zip + 1 个文件夹 + `tacz_default_gun`），合计约 3640 把枪。
2. 启动 GUI，选择有效存档/数据包，点击“开始生成”。
3. 约 150 ms 后点击“停止任务”（按钮变为“将在当前包后停止”）。
4. 观察日志与完成时间。

**证据**

- 停止点击时间：`0.259 s`；任务结束时间：`0.657 s`。
- 日志顺序：
  - `处理完成: 共处理 3 个枪包，提取 3640 个枪械数据，0 个近战武器/投掷物，0 个配件`
  - `处理已停止`
  - `× 用户停止`
- Toast：`已请求停止，将在当前包处理完后停止`。
- 输出目录无战利品表文件（停止发生在生成阶段前），但 3 个包全部完成了扫描/解析。
- 代码定位：`ntlg_lootgen.py` 的 `run_processing()` 只在并行阶段前后检查 `stop_requested`；`parallel_extract_and_process()` 没有取消令牌，`ThreadPoolExecutor` 的上下文会等待所有 future；`tlg_ui/modern_gui.py` 的 `stop_processing()` 只设置标志并改按钮文案。
- 该问题在 `docs/audit/FINDINGS.md` 的 H-05 已记录，本次 v1.0.0 未修复，且新 UI 的文案进一步承诺了“当前包后停止”。

**影响**

停止按钮对正在处理的包无效；用户只能等整批完成或强制结束进程。不会损坏输出，但属于核心运行控制失效。

### P2

| 编号 | 级别 | 问题 | 结论 |
|---|---|---|---|
| P2-01 | P2 | 8 线程/多包时包计数可能回退（如 15/16 → 1/16） | 进度展示不单调，最终 N/N 正确 |
| P2-02 | P2 | 选中态分段按钮 hover 触发 `TclError: unknown color name "Palette.MUTED_LIGHT"` | 高级设置/控制台 hover 报错 |
| P2-03 | P2 | 最小窗口/长路径布局截断：输出路径、黑名单路径、最近活动 | 1000×720 下信息不可完整阅读 |
| P2-04 | P2 | `pack.mcmeta` 的 `description` 与行为契约 7.2 不一致 | 契约/基线未同步，非玩法影响 |
| P2-05 | P2 | 重复包仍按路径排序任意指定 `main`，未让用户选择 | 与契约 6 的 C-01 及“不会自动选择主包”文案冲突 |
| P2-06 | P2 | 品牌/文档/构建残留：旧作者文案、`TLG_THEME` 文档、旧审计脚本、旧 dist 产物 | 发布物与文档一致性风险 |

#### P2-01 进度包计数在 8 线程下回退

**复现步骤**

1. 构造 16 个 zip 枪包（每包 40 把枪），使用 `parallel_extract_and_process(..., max_workers=8)`。
2. 记录 `extract_start` / `extract_done` / `overall` 事件，按 GUI 的 `handle_progress_event()` 同一规则演算 `done`。
3. 观察 `done` 序列。

**证据**

- 事件模型序列出现：`... 14, 15, 1, 2, 3 ...` 与 `... 15, 16, 7, 8 ...`。
- 具体回退：事件 30 `15 → 1`；事件 38 `16 → 7`。
- 原因：`tlg_ui/modern_gui.py` 的 `extract_start` 分支使用 `p["done"] = max(0, index - 1)`，没有与已有 `done` 取最大值；后启动的 worker 会在 `overall` 已推进到较大值后又把计数拉回。
- 专项单 zip + 单文件夹测试：`包 0/3 → 1/3 → 3/3`（2/3 因 100 ms 渲染 tick 未采样到）；最终 `3/3`，**不是常量 0**。

**影响**

用户会看到进度条回跳；不影响输出和最终完成状态。建议 `extract_start` 也使用 `p["done"] = max(p["done"], index - 1)`，并明确 `overall` 与 start 事件的先后语义。

#### P2-02 选中态分段按钮 hover 报 TclError

**复现步骤**

1. 启动 GUI，打开“高级设置”。
2. 将鼠标移到已选中的线程“4”上；或打开控制台，将鼠标移到已选中的“日志”标签。
3. 观察 stderr / Tk 回调异常。

**证据**

- 直接触发 `_on_enter()` 得到：
  `_tkinter.TclError: unknown color name "Palette.MUTED_LIGHT"`
- 代码位置：`tlg_ui/modern_gui.py` 的 `_build_drawer()` / `_build_advanced_drawer()` 中 `selected_hover_color="Palette.MUTED_LIGHT"`（当前约 643、716 行）。
- 该字符串是字面量，不是 `Palette.MUTED_LIGHT` 常量；CustomTkinter 的 `_check_color_type()` 只校验类型，不校验颜色名，构造时不会失败，hover 时才由 Tk 报错。

**影响**

选中项 hover 时产生 Tk 回调异常，可能刷 stderr、破坏 hover 视觉状态；不导致主窗口崩溃。应改为 `Palette.MUTED_LIGHT`。

#### P2-03 最小窗口与长路径布局截断

**复现步骤**

1. 启动 GUI，将窗口设为最小尺寸 `1000×720`。
2. 选择 `Summit / nrg_maincontrol`，观察“目标与输出”卡片底部的 `OUT ...` 路径。
3. 打开“高级设置”，观察黑名单路径输入框；回到主界面观察“最近活动”卡片。
4. 在 1200×780 下重复观察输出路径。

**证据**

- 1200×780：`output_path_label` 实际宽 480 px，请求宽 495 px，末尾被截断（截图 `/tmp/pl_audit/current-main.png`）。
- 1000×720：输出路径截断更明显；`activity_text` 实际高 26 px，请求高 48 px，底部 Ctrl + 反引号（打开完整控制台）提示不可见（截图 `/tmp/pl_audit/current-min-clean.png`）。
- 高级设置：黑名单 `CTkEntry` 宽约 128 px，路径显示为 `/tmp/pl-gui-probe...` 截断；无 tooltip/复制按钮。
- 代码：`tlg_ui/modern_gui.py` 的 `output_path_label` 未设 `wraplength`，`_build_activity_card()` 的高度依赖父容器剩余空间。

**影响**

用户无法在界面上核对完整输出路径/黑名单文件；不影响生成结果，但属于明确的最小窗口布局缺陷。

#### P2-04 `pack.mcmeta` 描述与行为契约不一致

**复现步骤**

1. 新建数据包，或运行 CLI 生成 fixture。
2. 查看 `saves/<save>/datapacks/<datapack>/pack.mcmeta`。

**证据**

- 实际输出：
  ```json
  {"pack":{"pack_format":15,"description":"Pulses Loom v1.0.0 · TaCZ loot table"}}
  ```
- `docs/architecture/BEHAVIOR_CONTRACT.md` 7.2 冻结值：
  ```json
  {"pack":{"pack_format":15,"description":"Tacz loot table，generated by NTLG Public v6"}}
  ```
- `CHANGELOG.md` 明确写“`pack.mcmeta` 仅更新产品描述”，说明是有意改名；但契约文档未同步。
- `tests/baseline/capture_baseline.py` 的 `canonical_outputs()` 明确跳过 `pack.mcmeta`，所以语义基线和 `tests/run_all.py` 不会发现该差异。

**影响**

严格按 v6 契约验收时，新建数据包的元数据不是逐字一致；不影响 Minecraft 加载与掉落逻辑（`pack_format=15` 保持）。建议二选一：更新契约 7.2 并记录为显式品牌变更，或恢复旧描述。

#### P2-05 重复包仍任意指定 main，未让用户选择

**复现步骤**

1. 在临时 `tacz/` 中放两个内容完全相同的 zip：`dup_main.zip`、`dup_copy.zip`（同命名空间/同路径/同哈希）。
2. 启动 GUI，点击开始；确认安全提示“保留全部并继续”。
3. 打开控制台/问题页查看重复组。

**证据**

- 提示文案：`安全模式：本界面不会自动选择主包或删除文件，将保留全部枪包继续。`
- 实际面板：
  - `发现 1 组重复枪包，共 1 个重复副本。`
  - `◆ dupns: dup_copy.zip  ←  1 个候选`
  - `    dup_main.zip`
- 由于 `find_duplicate_packages()` 按完整路径排序取第一个为 `main`，副本 `dup_copy.zip` 被显示为主包。
- 两个源文件均仍存在，未被删除；这是安全通过项，但“主包/候选”的标注不符合契约 6 的 C-01 以及“不会自动选择主包”的承诺。

**影响**

用户可能误以为 `dup_copy.zip` 是原始/权威包；因为实际处理全部包，输出不受影响，但重复组语义仍不完整。契约要求新 UI 必须让用户选择，当前未实现。

#### P2-06 品牌、文档与构建残留

**复现步骤/证据**

- `ntlg_lootgen.py` 模块 docstring 与 `run_console_fallback()` 仍写 `作者: NimShade & DeepSeek`；`APP_AUTHOR = "Pulses0 Studio"`，现代主界面 header 也显示 `PULSES0 STUDIO`。原始作者署名应保留，但回退路径没有“Pulses0 Studio 出品”信息，容易与新品牌混淆。
- `CHANGELOG.md` 写主题通过 `TLG_THEME` 切换；`README.md` 写 `PULSES_LOOM_THEME`。代码两者都支持（`tlg_ui/modern_gui.py`），属文档不一致。
- `scripts/audit_snapshot.py` 仍写 `"project": "TLG"`、`"version": "NTLG Public v6.0.6"`，并引用 `dist/NTLG-v6`；与当前 v1.0.0 发布流程不一致。
- `dist/` 同时存在旧的 `NTLG-v6.exe`、`NTLG-v6` 与新的 `Pulses-Loom`；构建脚本/CI 已统一使用 `Pulses-Loom.spec`，但旧产物若被打包脚本按 `dist/*` 收集，存在误带风险。
- 入口与构建主路径一致：`pulses_loom.py`、`Pulses-Loom.spec`、`build_exe.sh`、`build_exe.bat`、`.github/workflows/build.yml` 均指向 `Pulses-Loom`；`dist/Pulses-Loom` 实测可启动 GUI，headless 也能生成 15 个 JSON 产物。

**影响**

不阻塞功能，但对外发布/排障时会出现“TLG / NTLG v6 / Pulses Loom”混用，建议发布前清理旧产物并同步文档。

---

## 三、通过项清单

### 3.1 自动化测试

| 项目 | 结果 |
|---|---|
| `python tests/run_all.py`（最新工作区，`DISPLAY=:98`） | **PASS**：syntax、fixture、baseline、verify_all、e2e_dup、modern_start、real_pack 全部 PASS；`RESULT PASS: Pulses Loom v1 verification` |
| `python tests/real_pack_smoke.py` | **PASS**：`{'packages': 1, 'guns': 10, 'attachments': 4, 'melee': 0}`，`problems: 无` |
| v6.0.6 语义基线 | **PASS**：`15 outputs match the v6.0.6 semantic baseline` |
| 全回归 | **PASS**：GUI/CLI/旧解压/回归四条流程一致；GUI 输出 15 文件与 CLI 一致 |

### 3.2 输出契约

- 路径与文件名：`random_game/loot_tables/tacz_gun.json`、`melee.json`、`firearms_loot_expansion/loot_tables/<type>.json`、`attachments_loot_expansion/loot_tables/<type>.json` 全部符合契约 7.1。
- `tacz_gun.json`：`type=minecraft:generic`，单 pool，`rolls=1`，条目 `tacz:modern_kinetic_gun`、`weight=1`、`set_nbt` tag 字段顺序/单引号符合契约。
- 类型附表：7 个非空类型文件，`rolls=1`，条目数与主表一致；无数据的类型不生成。
- 配件附表：`scope=9`、`laser=1`、`grip/muzzle/extended_mag/stock=2`，与契约 7.5 完全一致。
- 近战表：`lrtactical:melee`、`weight=6`、`MeleeWeaponId` 使用双引号，符合契约 7.6。
- `pack.mcmeta`：`pack_format=15` 正确；仅 `description` 有 P2-04 所述品牌差异。
- 真实枪包 GUI vs CLI：各 9 个文件，文件名/内容逐项比较无差异；GUI 指标 `10 枪 / 4 配件 / 0 近战`。

### 3.3 GUI 功能

- **存档/数据包选择**：`Summit / nrg_maincontrol` 自动选中；切换存档时输出路径即时更新；数据包下拉包含 `＋ 创建新数据包`。
- **新建数据包**：默认名 `ntlg_tacz_loottable`；合法名创建成功并写入 `pack.mcmeta`；空名、`..`、`a/b`、超长名被拒绝；“ok name”这类带空格名称可创建。
- **NRG 适配**：存在 `Summit/nrg_maincontrol` 时默认开启，存档/数据包/输出目录强制指向 NRG；不存在 Summit 时自动关闭并提示“未检测到 Summit，使用手动选择”；切换存档/数据包时询问是否关闭 NRG，取消会恢复 Summit，确认后关闭。
- **枪械主表/类型表/配件表/近战表开关**：四个开关全部关闭时任务成功但无输出文件；全部开启时 fixture 输出 `11 枪 / 7 配件 / 2 近战`；单独关闭路径代码逻辑完整。
- **线程 2/4/6/8**：分段选择器值正确；实测 2 线程与 4 线程 GUI 均能完成，8 线程核心路径完成（16 包）；`thread_count_var` 传入核心。
- **黑名单浏览/重置**：浏览可更新路径变量；重置回默认 `<runtime>/tacz/blacklist.txt`；精确、`ns:*`、`!id` 语义实测符合契约（`packa:*` + `!packa:ak` 保留 ak）。
- **lrtactical 开关**：临时 `mods/lrtactical-test.jar` 开启时近战从 2 增至 4；`--no-lrtactical`/关闭时保持 2。
- **完成后打开主表**：开关默认关闭；打开后用 stub 验证调用路径精确指向 `.../tacz_gun.json`。
- **开始/停止提示**：开始按钮能启动；停止按钮会显示“将在当前包后停止”的提示（但见 P1-01，实际不即时停止）。
- **进度包计数**：专项验证见下节，非常量 0，最终 N/N。
- **枪械/配件/近战统计**：fixture `11/7/2`，真实包 `10/4/0`，MetricCard 最终值与结果一致。
- **最近活动/日志/问题控制台**：最近活动显示最近日志；日志/问题双标签可切换；问题计数与错误条目可见；重复包详情进入问题页。
- **错误/空/禁用状态**：源目录不存在时提示“找不到 tacz 目录”并保持可重试；源目录无枪包时提示“没有找到任何枪包，已停止。”；处理中开始按钮 disabled、停止按钮 normal，结束后恢复。
- **布局**：1200×780 主界面完整；1000×720 可启动但存在 P2-03 截断。

### 3.4 重复包安全

- 两组内容相同的 zip 被识别为 1 组重复 / 1 个副本；提示明确“不会自动选择主包或删除文件”。
- 点击继续后两个 zip 都仍存在，均参与处理；问题页显示重复组详情。
- 未执行任何真实删除；临时目录测试后仅清理临时目录。

### 3.5 产品/入口/构建

- `APP_NAME="Pulses Loom"`、`APP_VERSION="1.0.0"`、`APP_AUTHOR="Pulses0 Studio"`；主窗口标题 `Pulses Loom — TaCZ Loot Generator`，header 显示 `PULSES LOOM / PULSES0 STUDIO`。
- 新入口 `pulses_loom.py` 可用；旧入口 `ntlg_lootgen.py` 保留；`Pulses-Loom.spec`、`build_exe.sh`、`build_exe.bat`、CI 均指向新名称。
- `dist/Pulses-Loom` 实测：GUI 可启动；headless 生成 15 个 JSON（含 `dmr.json`）和 `pack.mcmeta`，退出码 0。
- `tests/run_all.py` 最新结果为 `RESULT PASS`。

### 3.6 进度包计数专项（任务第 5 项）

**测试 A：1 个 zip + 1 个文件夹 + `tacz_default_gun`，共 3 包 / 3040 枪**

- 记录到 `包 0 / 3` → `包 1 / 3` → `包 3 / 3`；最终 `3/3`、`100%`、状态 `✓ 处理完成`。
- 2/3 未在 100 ms 渲染 tick 中采样到，但计数确实增长，不是常量 0。

**测试 B：1 个 zip + 5 个文件夹 + `tacz_default_gun`，共 7 包**

- 记录到 `0/7 → 1/7 → 3/7 → 4/7 → 5/7 → 7/7`；最终 `7/7`、`100%`。
- 说明 zip 与文件夹包都能推进计数。

**测试 C：16 包 / 8 线程的事件模型**

- `done` 出现 `15 → 1`、`16 → 7` 回退（P2-01）；最终仍到 `16/16`。
- 因此“不是常量 0、最终 N/N”通过；“严格单调递增”未通过，已单列为 P2-01。

---

## 四、v6 行为契约对照

| 契约项 | 结果 | 说明 |
|---|---|---|
| 7.1 输出目录/文件名 | 通过 | 15 个产物路径与文件名一致 |
| 7.2 `pack.mcmeta` | **部分通过** | `pack_format=15` 正确；`description` 改为 Pulses Loom 品牌文案（P2-04） |
| 7.3 枪械主表 | 通过 | 单 pool、`rolls=1`、`tacz:modern_kinetic_gun`、`weight=1`、NBT 单引号/字段顺序一致 |
| 7.4 类型附表 | 通过 | 非空类型才创建，`rolls=1`，条目顺序按主表继承 |
| 7.5 配件附表 | 通过 | `scope=9` / `laser=1` / 其余=2，`AttachmentId` 单引号 |
| 7.6 近战表 | 通过 | `lrtactical:melee`、`weight=6`、`MeleeWeaponId` 双引号 |
| 7.7 顺序/JSON 格式 | 通过 | `indent=2`、`ensure_ascii=False`、语义基线一致 |
| 8 GUI 默认值 | 通过 | NRG 开、线程 4、四开关开、打开主表关、lrtactical 开、默认包名正确 |
| 9 CLI | 通过 | `--headless`、`--saves-root`、`--threads`、`--blacklist`、`--no-lrtactical`、`--legacy-extract`、`--report`、`--quiet` 均存在；fixture 退出码 0 |
| 10 兼容红线 | 除 P2-04 外通过 | 路径/JSON/NBT/权重/rolls/`pack_format` 未变；黑名单/重复包旧语义保留 |

---

## 五、已知遗留（契约已标注，不计入本次 P 级新增回归）

- `!namespace:*` 反选仍不生效（BEHAVIOR_CONTRACT 5 已知缺陷）。
- 配件不应用黑名单（契约 H-02）；实测 `packa:scope_acog` 仍在配件表中。
- `.ZIP` 大写扩展名不会被枚举（契约 2.1 已知缺陷）。
- 重复包 `main` 按路径排序选择（契约 C-01）；P2-05 是它在新 UI 中的可见表现。
- `pack.mcmeta` 对已存在数据包是否覆盖，GUI 新建路径会覆盖，CLI 仅在目录不存在时创建；与 C-06 的描述存在路径差异，建议在契约中明确。

这些是 v6 已记录的行为，不是本次 UI 升级新引入；如果 v1.0.0 对外宣称“业务完整”，建议列入 backlog 并在发布说明中说明。

---

## 六、最终是否可交付

**核心业务：可交付候选版。** 输出格式、真实枪包、重复包安全、NRG、开关、统计和 CLI/GUI 一致性均通过；无 P0。

**正式版：不建议直接交付。** 需先修复 P1-01（停止控制与文案不一致），并至少处理 P2-02（hover 异常）、P2-03（最小窗口截断）、P2-04（契约/描述同步）。P2-01、P2-05、P2-06 可排入 v1.0.1 或发布说明。

若产品明确接受“停止只在阶段边界生效”，则 P1-01 可降级为 P2，但必须修改文案，不能再承诺“当前包处理完后停止”。

---

### 附：本次未修改声明

本次审查未写入或删除任何源码、真实枪包、存档；手工测试产物均位于 `/tmp/pl_*`。本报告是唯一写入 `audit/` 的文件。
