# TLG 现状审计报告

- 审计对象：`TLG`（原目录 `ntlg-tacz-lootgen`，产品名 `NTLG Public v6`）
- 审计版本：`v6.0.6`
- 基线提交：`ae6d90c`（`main`，tag `v6.0.6`）
- 审计日期：2026-12-10
- 审计范围：源码、Git 历史、测试、构建、打包、Windows/Linux 运行路径、GUI 截图、典型输入输出
- 结论等级：**可以进入升级，但必须先建立行为基线并先修数据安全问题**

> 本轮不改变业务规则、输出格式和现有功能。本文档描述的是“现状”，不是目标设计。
> 目标设计见 [`../architecture/TARGET_ARCHITECTURE.md`](../architecture/TARGET_ARCHITECTURE.md)。

---

## 1. 执行摘要

TLG 是一个功能完整、已经过真实用户迭代的 Minecraft TaCZ 战利品表生成器。它的核心业务逻辑是正确的：从 `tacz/` 扫描枪包，按枪械类型、配件类型、近战武器生成固定结构的数据包 JSON；GUI 与 CLI 共用同一套处理函数；v6 的 zip 内存解析、单次遍历和黑名单索引把基准耗时从 1.11s 降到 0.24s（本机 4 线程、1200 枪械，约 4.55x）。

但当前实现是典型的“单文件桌面工具”：

- **2,698 行、117 KB、94 个函数、3 个类**，最大函数 `run_processing` 166 行、`start_processing` 165 行、`process_scanned_data` 152 行。
- 领域规则、文件系统、zip 解压、线程池、Tkinter UI、CLI、报告生成全部耦合在一个模块里。
- 没有领域模型；跨层数据是裸 `dict` / `tuple`，字段名靠约定。
- 没有前后端边界；GUI 与 CLI 各自重复实现“枚举枪包 → 处理 → 生成 → 收尾”。
- 没有数据库、配置层或可替换的存储接口。
- 现有测试能证明 v5/v6 输出一致，但没有覆盖删除、路径、损坏包、取消、重复 ID、BOM/注释等高风险边界。

审计发现 **6 个严重、11 个高、17 个中、6 个低** 级别问题（详见 `FINDINGS.md`）。其中三类必须先处理，否则后续 UI 和架构升级会把数据风险放大：

1. **重复包“主包”按文件名字典序选择**：`三角洲枪包 - 副本.zip` 可能被当成主包，用户点“是”会把原始包移入回收站。
2. **旧解压模式会删除同名用户文件夹**：`PackA.zip` 与用户自己的 `PackA/` 并存时，`shutil.rmtree(extract_folder)` 会先删掉 `PackA/`。
3. **回收站失败会静默退化为永久删除**：Linux 的 `trash-put`/`gio` 未检查退出码，macOS 的 `osascript` 也未检查结果；失败后代码直接 `os.remove`/`shutil.rmtree`。

这不是“代码风格问题”，而是升级前必须封住的破坏性路径。建议在 Phase 1 先做 **安全修复 + 行为基线冻结**，再开始 UI/API 拆分；不要先搬 UI。

---

## 2. 审计方法与证据

| 类型 | 方法 | 证据 |
| --- | --- | --- |
| 源码 | 逐段阅读 2,698 行；AST 统计函数、分支、导入、死代码 | `audit/metrics.json` |
| 行为 | 运行现有回归、GUI E2E、CLI 快/慢路径、基准 | 本文第 7 节 |
| 边界 | 在 `/tmp` 构造临时枪包，验证重复、BOM、注释、路径、覆盖等 | `docs/audit/EDGE_CASE_PROBES.md` |
| UI | Xvfb `:99` 启动真实 Tkinter 窗口并截图 | `audit/gui-before.png` |
| 构建 | 检查 spec、bat、CI、已有 Linux/Windows 产物 | 本文第 10 节 |
| 历史 | 查看 Git log/tag、未提交变更、远端 | `git log --oneline --decorate -15` |

本机环境：

- Python `3.11.2`，Tk `8.6`
- Linux x86-64；Xvfb `:99` 可用
- 源码目录已从 `/home/admin/NS/ntlg-tacz-lootgen` 移至 `/home/admin/NS/TLG`
- 迁移后 `.venv/bin/pip` 的 shebang 仍指向旧路径，已确认失效；这不是业务代码问题，但会影响后续开发，需在环境准备时重建虚拟环境

---

## 3. 项目现状

### 3.1 代码规模

| 指标 | 数值 |
| --- | ---: |
| Python 文件（主程序） | 1 |
| 主程序行数 | 2,698 |
| 主程序字符数 | 117,530 |
| 函数 | 94（其中 92 个具名函数） |
| 类 | 3（`BlacklistIndex`、`LootTableGeneratorGUI`、`SHFILEOPSTRUCT`） |
| 最大函数 | `run_processing` 166 行 / 约 60 个分支 |
| 第二大函数 | `start_processing` 165 行 / 约 43 个分支 |
| 第三大函数 | `process_scanned_data` 152 行 / 约 42 个分支 |
| 外部运行时依赖 | 仅标准库；GUI 需要 Tkinter；Windows 回收站可选 `winshell` |
| 打包依赖 | PyInstaller `6.22.3` |
| Git 跟踪文件（迁移前） | 2,147 个（包含 `.venv`、`build`、`dist`，见 10.1） |

### 3.2 运行形态

```
┌─────────────────────────────────────────────────────────────┐
│ ntlg_lootgen.py                                             │
│                                                             │
│  Tkinter GUI  ─┐                                            │
│                ├──> start_processing / run_processing       │
│  CLI --headless┘         │                                  │
│                          ├── scan_pack / process_scanned    │
│                          ├── find_duplicate_packages        │
│                          ├── parallel_extract_and_process   │
│                          ├── generate_*_loot_tables         │
│                          └── save / create_datapack         │
│                                                             │
│  运行目录约定：<exe或脚本目录>/saves、/tacz、/mods           │
└─────────────────────────────────────────────────────────────┘
```

没有 Web 服务、没有 API、没有持久化配置；所有路径都相对于程序运行目录。

### 3.3 功能地图

| 功能 | GUI | CLI | 核心函数 |
| --- | --- | --- | --- |
| 枚举存档/数据包 | 有 | `--save/--datapack` 直接指定 | `get_saves_list`、`get_datapacks_list` |
| 创建数据包 | 有（可输入名称） | 不存在时自动创建 | `create_datapack` |
| 枪包枚举 | 有（zip + 含 `data/` 的文件夹 + 默认包） | 同左，但排序 | `start_processing`、`_enumerate_packages` |
| 重复包检测 | 有；询问是否移入回收站 | **不检测、不删除** | `find_duplicate_packages` |
| 黑名单 | 有（文件选择/重置） | `--blacklist` | `load_blacklist_from_file`、`BlacklistIndex` |
| lrtactical 近战提取 | 有开关 | `--no-lrtactical` | `process_lrtactical_mod` |
| 枪械主表 | 可开关 | 总是生成（有数据时） | `generate_combined_loot_table` |
| 枪械类型附表 | 可开关 | 总是生成（有数据时） | `generate_type_loot_tables` |
| 配件副表 | 可开关 | 总是生成（有数据时） | `generate_attachment_loot_tables` |
| 近战表 | 可开关 | 有数据时生成 | `generate_melee_loot_table` |
| 错误/统计 | 双栏文本 | 摘要 + 可选 `--report` | `run_processing`、`run_headless` |
| 打包 | Tk + PyInstaller | 同左 | `NTLG-v6.spec` |

---

## 4. 业务数据流

### 4.1 输入

```
<runtime>/
├── saves/
│   └── <save>/datapacks/<datapack>/
│       ├── pack.mcmeta
│       └── data/...
├── tacz/
│   ├── packA.zip                 # 枪包（zip）
│   ├── packB/                    # 枪包（文件夹，含 data/）
│   ├── tacz_default_gun/         # TaCZ 默认枪包（特殊）
│   └── blacklist.txt             # 默认黑名单
└── mods/
    └── *lrtactical*.jar          # 近战武器来源
```

枪包内部结构（扫描器只认这四类路径）：

```
data/<namespace>/index/guns/<gun_id>.json          -> 枪械 index（type）
data/<namespace>/data/guns/<gun_id>_data.json      -> 枪械数据（ammo / fire_mode）
data/<namespace>/index/attachments/<att_id>.json   -> 配件 index（type）
data/<namespace>/index/melee/<melee_id>.json       -> 近战/投掷物 index
```

注意：扫描器不要求 `data/` 位于 zip 根目录；只要路径尾部是 `.../index/guns` 等即可匹配，所以带顶层文件夹的 zip 也能处理。

### 4.2 处理顺序

1. GUI 先做 `find_duplicate_packages`，展示重复/补充包，询问是否把重复副本移入回收站。
2. 枚举包：`*.zip` + 含 `data/` 的文件夹 + `tacz_default_gun`。
3. 每个包：
   - zip 默认在内存中 `scan_pack`；
   - 失败则回退到解压（`process_zip_by_extracting`）；
   - 文件夹直接 `scan_pack`。
4. 从 `index/guns` 得到 `gun_type`；从 `data/guns` 得到弹药和开火模式。
5. 生成主表、类型表、配件表、近战表。
6. 写 JSON；可选打开主表。

### 4.3 输出

```
saves/<save>/datapacks/<datapack>/
├── pack.mcmeta
└── data/
    ├── random_game/loot_tables/
    │   ├── tacz_gun.json       # 枪械主表
    │   └── melee.json          # 近战表（有数据时）
    ├── firearms_loot_expansion/loot_tables/
    │   ├── shotgun.json
    │   ├── mg.json
    │   ├── sniper.json
    │   ├── rifle.json
    │   ├── dmr.json
    │   ├── pistol.json
    │   ├── smg.json
    │   └── rpg.json            # 只写有数据的类型
    └── attachments_loot_expansion/loot_tables/
        ├── grip.json
        ├── muzzle.json
        ├── extended_mag.json
        ├── laser.json
        ├── stock.json
        └── scope.json          # 只写有数据的类型
```

完整字段、NBT、权重、rolls 见 [`../architecture/BEHAVIOR_CONTRACT.md`](../architecture/BEHAVIOR_CONTRACT.md)。

---

## 5. 架构与可维护性审计

### 5.1 职责耦合

`ntlg_lootgen.py` 同时承担：

1. **领域规则**：枪种、配件类型、权重、弹药/开火模式推断。
2. **基础设施**：zip 读取、文件夹遍历、回收站、文件写入、`pack.mcmeta`。
3. **应用编排**：重复检测、线程池、进度回调、错误聚合。
4. **表现层**：Tkinter 布局、队列、日志、弹窗。
5. **入口层**：GUI 启动、`argparse` CLI、报告。
6. **打包配置**：版本字符串、窗口标题、图标路径。

这导致任何 UI 改动都可能触碰领域代码，任何领域改动都必须跑 GUI 才能验证。

### 5.2 重复实现

- `start_processing`（GUI）和 `_enumerate_packages`（CLI）各自实现包枚举。
- `run_processing`（GUI）和 `run_headless`（CLI）各自实现“生成四类表 + 写文件”。
- 两者的错误处理、摘要、默认开关不一致（例如 CLI 不做重复检测）。
- 生成函数只返回 `(path, message)`，没有统一的结果对象；上层靠字符串前缀 `✓`/`❌` 判断日志级别。

### 5.3 数据契约靠约定

- `gun_results` 是 `(full_gun_id, ammo_amount, fire_mode, gun_type)` 四元组。
- `attachment_items` 是带 `id/type/namespace/attachment_id/file_path` 的字典。
- `error_entries` 是带多个可选键的字典。
- `processed_packages` 是 `set`，直接进入返回值，无法 JSON 序列化；CLI 报告不得不绕开它。
- 没有类型别名、`dataclass`、`TypedDict` 或 schema 校验。

### 5.4 死代码与历史包袱

heuristic 检查发现 5 个从未被调用的函数：

- `find_gun_data_files_in_folder`
- `find_attachment_files_in_folder`
- `load_index_files_from_folder`
- `get_namespace_file_structure`
- `get_package_namespaces`

它们大多是 v5 的四次 `os.walk` 实现残留。`find_melee_files_in_folder` 仍被 lrtactical 提取使用；`is_blacklisted` 只在旧 helper 中使用。保留死代码会增加审查成本，也会让后续拆分误以为它们仍是主路径。

### 5.5 版本字符串散落

`NTLG Public v6` / `v6.0.6` 出现在：模块 docstring、窗口标题、日志、`pack.mcmeta` 描述、README、CHANGELOG、spec、bat、CI、报告。没有单一版本源。升级到 v7 时容易出现“界面是 v7、数据包描述还是 v6”的不一致。

### 5.6 结论

当前结构适合“一个人快速修 bug”，不适合“多页面 UI + 前后端分离 + 功能拆分”。建议先按 `TARGET_ARCHITECTURE.md` 的端口/适配器结构拆出领域层，再做 API 和前端；不要直接在 Tkinter 上继续堆页面。

---

## 6. 正确性与数据安全审计

完整清单见 [`FINDINGS.md`](FINDINGS.md)，这里列出对升级影响最大的项。

### 6.1 严重：重复包主包选择可能删错文件

`find_duplicate_packages` 在内容完全相同的组里执行：

```python
identical = sorted(identical)
main_pkg, copies = identical[0], identical[1:]
```

它按完整路径字典序选“主包”，没有任何“原始包/副本包”语义。实测：

```
主包: 三角洲枪包 - 副本.zip
副本: 三角洲枪包.zip
```

用户如果在弹窗点“是”，会把原始包移入回收站，留下“副本”作为主包。这是**数据丢失级**问题，且发生在处理开始前。

**升级要求**：在 UI/API 中必须把“保留哪一个”交给用户明确选择；默认保留文件名不含 `副本/copy/backup` 的包；任何删除都必须可撤销、可预览、可审计。修复前不得把重复包删除暴露给新前端。

### 6.2 严重：旧解压模式会删除同名用户文件夹

`process_zip_by_extracting` / `legacy` 分支：

```python
extract_folder = os.path.join(package_dir, os.path.splitext(package_name)[0])
if os.path.exists(extract_folder):
    shutil.rmtree(extract_folder)
```

如果用户同时有 `PackA.zip` 和自己的 `PackA/`（常见：先解压再看内容），处理 `PackA.zip` 会先删掉 `PackA/`，再解压覆盖。实测确认 `PackA/IMPORTANT.txt` 消失。

**升级要求**：临时解压必须使用系统临时目录或带随机后缀的专用目录；永远不要删除源目录中与包同名的目录。

### 6.3 严重：回收站失败静默退化为永久删除

`delete_to_recycle_bin` 在 Linux 上：

```python
subprocess.run(['trash-put', file_path], capture_output=True, check=False)
return True
```

不检查返回码；`gio trash` 同理；macOS 的 `osascript` 也不检查结果。失败后最外层 `except` 直接 `os.remove`/`shutil.rmtree`。界面却显示“已移动到回收站”。

**升级要求**：删除能力必须实现为独立端口，返回 `trashed | failed`，失败时绝不永久删除；UI 显示真实结果；提供“打开回收站/恢复说明”。

### 6.4 高：输出不是事务性的

- 写 JSON 直接 `open(..., 'w')`，崩溃会留下半个文件。
- 先写主表，再写类型表；中途失败会留下“新主表 + 旧附表”的混合状态。
- 不清理上一次生成、这一次不再生成的类型文件。实测：已有 `rifle.json` 时传空枪械列表，旧文件仍在。
- `create_datapack` 对已存在目录直接覆盖 `pack.mcmeta`，会破坏用户自定义的 `pack_format`/description。实测确认。

**升级要求**：
1. 先写入任务专属临时目录；
2. 全量成功后原子替换目标文件；
3. 生成 `manifest.json` 记录本次产物与哈希；
4. 清理本次不再产出的旧表，或明确提示“保留旧表”；
5. 覆盖 `pack.mcmeta` 前先读取并保留用户字段，或只在新建时写入。

### 6.5 高：错误条目展示不完整

`process_scanned_data` 会收集 `missing_texture_guns`，`parallel_extract_and_process` 也会汇总，但 GUI 的 `run_processing` 只遍历：

- `all_filtered_guns`
- `all_error_entries`
- `all_filtered_melee`
- `all_no_type_guns`

没有遍历 `all_missing_texture_guns`。因此“缺少贴图”只出现在摘要数字里，错误面板看不到具体 ID。这是用户反馈类问题的直接来源。

### 6.6 高：解析容错不足，类型会静默丢失

`parse_json_text` 先 `json.loads`，失败后 `clean_json_content` 只删除**整行** `//` 注释，不处理：

- UTF-8 BOM（`\ufeff` 开头）；
- 行尾 `//` 注释；
- `/* ... */` 块注释；
- 非 UTF-8 编码。

实测：带 BOM 的 index 和带行尾注释的 index 都被判为 `None`，枪械进入“无类型”，但不会给出“JSON 解析失败”的具体原因。用户只会看到“类型数据缺失”。

### 6.7 高：黑名单语义不一致

- `!namespace:*` 这种反选通配符**不生效**：`BlacklistIndex` 只把 `!` 后的字符串放进 `negations` 集合，匹配时做精确比较。
- 配件完全不经过黑名单；`process_scanned_data` 的 attachment 分支没有 `blacklist.matches`。
- `is_blacklisted` 与 `BlacklistIndex` 是两套实现，前者仍被 lrtactical 路径使用，二者对 `!ns:*` 的行为相同（都不支持），但未来容易分叉。

### 6.8 高：GUI 与 CLI 行为不一致

| 行为 | GUI | CLI |
| --- | --- | --- |
| 重复包检测 | 有 | 无 |
| 重复包删除 | 有 | 无 |
| 包枚举顺序 | `os.listdir` 未排序 | `sorted` |
| 缺失 `tacz_default_gun` 警告 | 有 | 无 |
| 生成开关 | 可勾选 | 总是生成 |
| 输出摘要 | 富文本 | 单行 + 可选 JSON |
| 失败退出码 | 关闭窗口/无 | `0/2/3`，未捕获异常为 1 |

同一批输入在 GUI 和 CLI 下可能得到不同的条目顺序，甚至不同的包集合（如果用户选择删除重复包）。v6 声称“输出顺序可复现”，但只保证了包级提交顺序，没有保证文件内条目顺序。

### 6.9 中：重复 ID 不去重

两个不同包如果都声明 `one:g1`，且不被判为重复（例如内容不同、用户选择保留），`all_gun_results` 会同时包含两个 `one:g1`。主表会出现重复条目，权重叠加；游戏内表现为同一把枪出现概率翻倍。当前没有“ID 冲突”检测或合并策略。

### 6.10 中：停止按钮不能真正停止

`stop_processing` 只设置 `self.stop_requested = True`；`parallel_extract_and_process` 不接收取消令牌，`ThreadPoolExecutor` 的 `with` 会等待所有 future 完成。用户点击“停止”后，界面显示“正在停止”，但所有包仍会跑完。关闭窗口时也只 `sleep(0.5)` 后 `destroy`，worker 线程可能在写文件。

### 6.11 中：实时统计并不实时

`all_gun_results` 等聚合字段只在 `parallel_extract_and_process` 返回后一次性赋值；`update_progress('parse_done')` 调用的 `update_totals()` 读取的仍是旧值（通常是 0）。因此“实时状态”的枪械/配件/近战数字在处理过程中不会增长，直到结束。

### 6.12 其他已验证边界

- `.ZIP` 大写扩展名不会被 GUI/CLI 枚举（只匹配 `.zip`）。
- `!ns:*` 反选不生效；`ns:scope1` 不会过滤配件。
- BOM/行内注释导致 `gun_type=None`，且 `no_type_guns` 可能重复计数（index 一次、data 一次）。
- `create_datapack('Save', '/tmp/escape')` 可写到 saves 根目录之外（绝对路径/`..`）。
- `lrtactical` 只取 `mods` 下文件名含 `lrtactical` 的**第一个** jar；多版本共存时选择不确定。
- `find_duplicate_packages` 对 `tacz_default_gun` 的 `tacz` 命名空间做了共享命名空间排除，默认包不会被误判；这是正确的，应保留。

---

## 7. 测试与基线

### 7.1 现有测试结果

| 命令 | 结果 |
| --- | --- |
| `tests/make_fixture.py` | PASS，生成合成 fixture |
| `tests/run_regression.py` | PASS：除新增 `dmr.json` 外，v5/v6 输出完全一致 |
| `tests/dup_repro.py` | PASS：`D_main.zip` ↔ `E_copy.zip`，无误判 |
| `tests/verify_all.py` | PASS：回归 / CLI 快路径 / 旧解压 / GUI 四条流程一致 |
| `tests/e2e_dup_gui.py` | PASS（但暴露“主包/副本”标签反转） |
| `tests/bench.py` | v5 1.11s vs v6 0.24s，4.55x |

GUI 测试使用 `DISPLAY=:99` 的 Xvfb；没有显示服务时 `verify_all.py` 的 GUI 段会失败（不是业务失败，是测试环境问题）。

### 7.2 新增行为基线

本轮新增：

- `tests/baseline/capture_baseline.py`：从当前 v6.0.6 生成 `audit/baseline/v6.0.6_cli_fixture.json`。
- `tests/baseline/check_baseline.py`：重新跑 CLI，比较 15 个产物的语义（文件集合、rolls、排序后的条目 NBT），不依赖原始字节顺序。
- 当前结果：`PASS: 15 outputs match the v6.0.6 semantic baseline`。

这个基线是后续拆模块、换 UI、改 API 时的“游戏行为不变”闸门。任何有意的输出变更都必须显式更新基线并在 PR 说明。

### 7.3 测试缺口

- 没有针对 `delete_to_recycle_bin` 的失败路径测试。
- 没有测试 `PackA.zip` + `PackA/` 同名冲突。
- 没有测试路径穿越、绝对路径数据包名。
- 没有测试 BOM、行尾注释、非 UTF-8、损坏 zip、zip bomb。
- 没有测试重复 ID、跨包命名空间冲突。
- 没有测试停止/取消、关闭窗口时的写入一致性。
- 没有测试 GUI 的统计数字、错误面板完整性、启动弹窗。
- CI 只在 tag / 手动触发，没有 `pull_request` 门禁。
- 没有 lint、类型检查、覆盖率。

---

## 8. 性能审计

### 8.1 已做对的

- v6 的 zip 内存解析避免了整包解压，真实整合包收益明显。
- `scan_pack` 单次遍历，合并了 v5 的四次 `os.walk`。
- `BlacklistIndex` 把 O(n) 黑名单扫描变成 O(1) 精确 + 前缀列表。
- 并行结果按提交顺序收集，包级顺序稳定。
- 基准 4.55x，方向正确。

### 8.2 仍需关注

- `scan_pack` 把每个 JSON 内容读入内存；超大枪包/大量附件时峰值内存与包大小线性增长。
- `find_duplicate_packages` 在 GUI 主线程执行；包很多或 zip 很大时，点击“开始”前会卡住。
- `ThreadPoolExecutor` 一次提交所有包，缺少背压；包数极多时 future 对象和排队任务会占用内存。
- 没有缓存：同一包重复扫描（重复检测、处理、哈希）会多次读取名称/内容。
- 进度只有“包数”，没有字节数/当前文件/ETA，用户无法判断大包还要多久。

### 8.3 目标

Phase 2 后把扫描做成可取消的 job，UI 只订阅事件；Phase 3 再考虑缓存与增量扫描。不要为了性能先改输出顺序。

---

## 9. UI / UX 审计

真实截图：`audit/gui-before.png`（1280×800 屏幕，窗口 900×700）。

### 9.1 观察

- 结构是“标题 → 存档/数据包 → 处理选项 → 实时状态 → 日志/错误双栏 → 状态栏”，信息齐全但层级平。
- 使用 emoji 作为结构图标（🔫、📊、⚔️、🎯、📂、📋、▶️、⏹️、🗑️）。在 Linux Tk 截图中大量显示为方框；Windows 不同版本也可能不一致。
- 标题 `Arial 14 bold`，正文 `Arial 9`，日志 `Consolas 8`；中文回退字体不可控。
- 副标题使用 `#5ee5f7` 亮青色，在白底上对比度不足。
- 固定 `900x700` + `minsize(900,700)`，在 1280×800 屏幕上状态栏已经贴近底部；高 DPI/小屏会拥挤。
- 右侧黑名单路径用 7pt 字体换行，信息密度高但可读性差。
- 主操作“开始处理”是右侧一个普通按钮，视觉权重低于标题和日志。
- 运行时统计数字在右侧小框，处理中不更新（见 6.11）。
- 日志/错误区是纯文本，没有过滤、搜索、复制、导出、按包分组。
- 启动时 NRG 适配检查会弹模态警告；没有 `Summit`/`nrg_maincontrol` 的新用户会被打断。
- Tk 原生 `messagebox` 的按钮文字受系统语言影响，截图中出现英文 `Yes/No`，与中文界面混排。

### 9.2 目标 UI 原则

- 用统一 SVG 图标库（Phosphor）替代 emoji；图标必须有文本或 `aria-label`。
- 语义化 design tokens，支持深/浅色；不再逐处写 hex。
- 以“任务”为中心：选择来源 → 预检 → 生成 → 结果/错误，而不是把所有控件堆在一个页面。
- 危险操作（删除重复包、覆盖数据包）必须二次确认，显示**完整路径、文件大小、修改时间、将保留/将删除的清单**。
- 进度必须可取消、可恢复视图；关闭窗口前必须处理未完成任务。
- 面向桌面，但布局可缩放；最小 1024×720，推荐 1280×800。
- 详细设计见 [`../architecture/UI_UX_BRIEF.md`](../architecture/UI_UX_BRIEF.md)。

---

## 10. 构建与发布审计

### 10.1 仓库卫生

迁移前 Git 跟踪 2,147 个文件，其中包含整个 `.venv`（PyInstaller、pip、site-packages）、`build/`、`dist/`。这带来：

- 仓库体积 39 MB `.git`；
- 每次依赖变化产生大量二进制 diff；
- 跨机器/跨目录移动后 `.venv/bin/pip` shebang 失效（本机已复现）；
- `build/*.toc` 保存旧绝对路径，移动后全部变成脏文件；
- PyInstaller 产物被当成源码审查，掩盖真正的源码变更。

**处理**：在 `upgrade/v7` 分支将 `.venv/`、`build/`、`dist/`、测试生成物从 Git 索引移除，保留工作区文件；更新 `.gitignore`。本轮不删除磁盘上的 `dist/NTLG-v6.exe`，它仍可作为旧版交付物。

### 10.2 打包配置

- `NTLG-v6.spec`：onefile + windowed + 显式 tkinter hidden imports，console=False，upx=True。
- `build_exe.bat`：另起一套 `--onefile --windowed --add-data` 参数，不读 spec；与 CI/spec 可能产生不同产物。
- `build_exe.sh`：创建 venv、安装最新 PyInstaller、调用 spec；没有锁定版本。
- CI：`windows-latest` + Python 3.11 + PyInstaller 6.22.3；构建后真实跑 exe 冒烟；Linux job 也构建并跑 headless。
- 没有 macOS 构建；没有代码签名/公证；没有版本资源（Windows file version/product version）。
- `icon.ico` 不存在，`set_window_icon` 永远走空分支。
- `README` 的下载说明仍写 v6.0.5 和旧 sha256，而当前 tag 是 v6.0.6，存在文档漂移。

### 10.3 目标

- 单一构建入口（spec 或 pyproject backend），bat/sh 只做环境准备后调用同一入口。
- CI 增加 `pull_request`：lint + 单测 + 基线 + 打包冒烟。
- 版本从单一 `version.py`/`pyproject.toml` 注入 UI、`pack.mcmeta`、exe 元数据。
- 保留 onefile 绿色版，但把前端静态资源、图标、字体、许可证一起打入。
- 增加 SHA256 清单和构建 provenance。

---

## 11. 依赖与许可

- 运行时只有 Python 标准库 + Tkinter；这是优点，升级时应尽量保持“离线可用”。
- 若引入 FastAPI/React/pywebview，需要把依赖锁文件、许可证清单和离线打包一起设计；不能要求用户装 Node。
- 仓库没有 `LICENSE` 文件，README 写“Public”但 GitHub 仓库为私有；升级/再分发前应确认授权与作者署名（NimShade & DeepSeek）。
- 新增第三方图标/字体必须记录许可证（Phosphor Icons、Noto Sans SC/Source Han Sans 等）。

---

## 12. 升级约束（必须保持）

以下属于“业务契约”，在 UI/架构升级中不得无意改变：

1. 输出路径与文件名：`random_game/loot_tables/tacz_gun.json`、`melee.json`；`firearms_loot_expansion/loot_tables/<type>.json`；`attachments_loot_expansion/loot_tables/<type>.json`。
2. `pack.mcmeta` 的 `pack_format = 15`（MC 1.20.1）。
3. NBT 字符串的键名、引号风格、`1b` 后缀、枪械/配件/近战物品 ID。
4. 各池 `rolls`：枪械/类型/近战 1；配件 scope 9、laser 1、grip 2、muzzle 2、extended_mag 2、stock 2。
5. 条目 `weight`：枪械 1、配件 1、近战 6。
6. 枪种顺序与别名映射；`dmr` 支持。
7. 黑名单精确/`ns:*` 语义；反选 `!id` 语义（当前 `!ns:*` 不支持，修复前不要假装支持）。
8. 重复检测只按枪械命名空间、先路径后内容哈希、共享命名空间排除。
9. 默认 `tacz_default_gun` 参与处理；缺失时警告但不阻断。
10. 现有 CLI 参数与退出码在 v7 迁移期保持兼容；旧命令至少可用到新前端稳定。

有意的行为变更（如 `!ns:*` 支持、附件黑名单、重复 ID 去重）必须单独列出、更新基线、写迁移说明，不能混在“重构”提交里。

---

## 13. 结论与建议

### 可以继续升级的理由

- 核心输出正确，v5/v6 回归和 GUI E2E 全过。
- 业务规则集中、可枚举，适合提炼成领域服务。
- 已有 fixture、回归脚本和真实 Windows exe，具备建立行为基线的基础。
- 代码虽大，但依赖极少，迁移风险可控。

### 必须先做的三件事

1. **冻结行为基线**：已新增 `tests/baseline/`，后续每个 PR 跑。
2. **封住数据安全路径**：重复包主包选择、同名目录删除、回收站失败永久删除；这三项在 Phase 1 完成，先于 UI。
3. **建立可取消的任务模型**：否则新前端只是把“点了没反应”的 Tk 体验复制到 Web。

### 建议的升级顺序

```
Phase 0  审计/基线/文档/仓库卫生（本轮）
Phase 1  安全修复 + 行为保持的领域层拆分（无 UI 变化）
Phase 2  FastAPI 本地服务 + 作业/事件模型（CLI 改为调用服务）
Phase 3  React 前端 MVP，与旧 GUI 并行
Phase 4  打包/桌面壳切换，默认新 UI
Phase 5  新功能/新页面/功能拆分
Phase 6  清理旧代码、发布 v7
```

详细任务见 [`../plan/UPGRADE_ROADMAP.md`](../plan/UPGRADE_ROADMAP.md) 和 [`../plan/BACKLOG.md`](../plan/BACKLOG.md)。

---

## 14. v1.0.0 UI 现代化实施记录（2026-12-10）

本轮在审计/基线之后追加完成 UI 现代化，产品同时更名为 **Pulses Loom**，由 **Pulses0 Studio** 出品，版本号重置为 **v1.0.0**。

### 14.1 实现

- `tlg_ui/theme.py`：Ink / Frost / Celadon 三套语义 token、阴影/高光 token。
- `tlg_ui/components.py`：`TechCard`（层叠短阴影 + 顶高光 + 底暗边）、`RaisedButton`（可按压、带基座）、`SlideDrawer`、`Toast`、`StepRail`、`ToggleRow`、`ChoiceDialog`。
- `tlg_ui/modern_gui.py`：首屏工作台、大号主 CTA、NRG 预设行、运行状态、三项统计、最近活动、高级设置抽屉、浅色控制台。
- `ntlg_lootgen.py`：保留 v6 业务控制器；新 UI 通过 `_LegacyLootTableGeneratorGUI.run_processing` 复用原有业务，避免行为漂移。
- `pulses_loom.py`：新入口；旧入口仍兼容。
- `Pulses-Loom.spec` / 构建脚本：新打包名称与 customtkinter assets。

### 14.2 修复

- 进度条不更新：v6 的 progress callback 把事件元组作为单个参数传入，`update_progress` 解包失败，导致包进度长期为 0。现在同时兼容 tuple/展开两种形式，并用线程安全进度模型 + 主线程 tick 渲染；zip 与文件夹枪包都会更新。
- 指标卡第三列被裁切：`MetricCard` 固定宽度改为 `width=1` + 等宽 grid；`TechCard.surface` 增加 grid 扩展。
- 高级设置/底部裁切：高级设置从占位行改为「生成内容」标题右侧入口 + 右侧抽屉；布局按 1200×760 调整，主界面无滚动条。
- 主 CTA 与卡片边界重叠：CTA 右侧增加 padding，卡片 surface/header 的 grid 扩展修正。

### 14.3 真实枪包

- 真实 Valorant 枪包：CLI 10 枪 / 4 配件 / 5 类型表；GUI 加最小默认包后 11 枪 / 4 配件 / 5 类型表，0 错误。
- 详见 `REAL_PACK_TEST.md` 与 `audit/gui-real-pack-v2.png`。

### 14.4 视觉版本

- `audit/gui-theme-ink.png`（默认）
- `audit/gui-theme-frost.png`
- `audit/gui-theme-celadon.png`
- 对比说明见 `UI_VARIANTS.md`。

### 14.5 未变

- 输出路径、JSON 结构、NBT、权重、rolls、`pack_format=15` 保持。
- 唯一可见输出元数据变化：`pack.mcmeta` 的 description 改为 `Pulses Loom v1.0.0 · TaCZ loot table`。
- 重复包仍然只提示、不自动删除（新 UI 安全模式）。
