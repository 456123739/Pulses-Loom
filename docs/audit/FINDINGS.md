# TLG v6.0.6 审计发现清单

- 代码基线：`ntlg_lootgen.py` @ `ae6d90c` / v6.0.6
- 级别定义：
  - **严重（Critical）**：可能造成用户数据丢失、任意路径写入，或生成结果在游戏内明显错误。
  - **高（High）**：主要功能错误、明显误导用户、破坏可复现性，或阻断后续升级。
  - **中（Medium）**：边界行为不一致、性能/UX 明显缺陷、维护成本。
  - **低（Low）**：代码卫生、文档漂移、可维护性改善。
- 统计：**6 严重 / 11 高 / 17 中 / 6 低，共 40 项。**

> 本清单是“现状审计”，不是本轮修复清单。Phase 1 只处理严重项 + 必要的高风险项；其余进入 backlog。

## 汇总表

| ID | 级别 | 领域 | 问题 | 位置 |
| --- | --- | --- | --- | --- |
| C-01 | 严重 | 数据安全 | 重复包“主包”按字典序选择，可能删除原始包 | `ntlg_lootgen.py:1008` |
| C-02 | 严重 | 数据安全 | 旧解压模式删除源目录同名用户文件夹 | `:1105-1124`, `:1160-1171` |
| C-03 | 严重 | 数据安全 | 回收站失败静默退化为永久删除 | `:1021-1102` |
| C-04 | 严重 | 安全 | 数据包名/存档名可路径穿越，任意目录写入 | `:162-180`, `:1962` |
| C-05 | 严重 | 数据一致性 | 输出非原子、失败留半成品、旧附表不清理 | `:1411-1530`, `:2183-2445` |
| C-06 | 严重 | 数据安全 | `pack.mcmeta` 被无条件覆盖 | `:162-180` |
| H-01 | 高 | 正确性/UI | `missing_texture_guns` 不进入错误面板 | `:2397-2418` |
| H-02 | 高 | 正确性 | 配件完全不经过黑名单 | `:629-735` |
| H-03 | 高 | 正确性 | BOM/行尾注释导致 JSON 解析失败并静默无类型 | `:238-262`, `:449-500` |
| H-04 | 高 | 一致性 | GUI 与 CLI 的重复检测/枚举/开关不一致 | `:2183`, `:2576` |
| H-05 | 高 | 可靠性 | “停止处理”不能取消线程池任务 | `:2349-2352`, `:1254` |
| H-06 | 高 | 正确性 | 跨包重复枪械 ID 不去重、不报冲突 | `:629-735` |
| H-07 | 高 | 正确性 | `!namespace:*` 反选通配符不生效 | `:506-541` |
| H-08 | 高 | 正确性 | 整个命名空间缺失时枪械静默无类型 | `:629-735` |
| H-09 | 高 | 仓库卫生 | `.venv/`、`build/`、`dist/` 全部入库 | `.gitignore` |
| H-10 | 高 | 质量门禁 | CI 只在 tag/手动触发，无 PR 门禁、lint、类型检查 | `.github/workflows/build.yml` |
| H-11 | 高 | 可靠性 | 多层 `except Exception` 吞错，0 个包也可能“成功” | `:1254-1370`, `:2355-2522` |
| M-01 | 中 | UI 状态 | “实时统计”处理中不更新 | `:2066-2072`, `:2148-2181` |
| M-02 | 中 | 兼容性 | 只识别小写 `.zip`，`.ZIP` 被漏扫 | `:2225`, `:2559` |
| M-03 | 中 | 可复现性 | GUI 包枚举未排序，文件夹内条目顺序依赖 OS | `:2225-2234`, `:592` |
| M-04 | 中 | 正确性 | 未知配件类型/未知近战类型静默丢弃 | `:700-735`, `:1448-1489` |
| M-05 | 中 | 正确性 | 开火模式启发式可能把字符串内容当成模式 | `:304-330` |
| M-06 | 中 | 正确性 | 弹药正则只取数组第一个整数，负数/对象会漏判 | `:264-302` |
| M-07 | 中 | UX | 启动时 NRG 检查弹模态框，硬编码 Summit | `:1833-1858`, `:1568` |
| M-08 | 中 | 兼容性 | lrtactical 只取第一个匹配 jar，多版本不确定 | `:1203-1252` |
| M-09 | 中 | 可靠性 | 临时解压目录用秒级时间戳，可能碰撞 | `:1223` |
| M-10 | 中 | 安全/性能 | zip 全量读入内存，无大小/压缩比/数量上限 | `:564-607`, `:1117` |
| M-11 | 中 | 性能/UX | 重复检测在主线程跑，大包会冻结界面 | `:2206-2212` |
| M-12 | 中 | UI | 固定 900×700、硬编码字体/颜色、无高 DPI 适配 | `:1554-1650` |
| M-13 | 中 | UI | 日志/错误只有纯文本，无过滤、搜索、导出、分组 | `:1777-1811` |
| M-14 | 中 | 构建 | `build_exe.bat` 与 spec/CI 是两套构建参数 | `build_exe.bat` |
| M-15 | 中 | 构建 | 无图标、无版本资源、无签名/公证 | `NTLG-v6.spec`, `:1627` |
| M-16 | 中 | UI | 中文界面混入系统语言 `Yes/No` 弹窗 | `:1908-1951` |
| M-17 | 中 | UX | 源目录不可选择、无最近路径/配置持久化 | `:1571` |
| L-01 | 低 | 维护性 | 5 个 v5 残留死函数 | `:332`, `:389`, `:449`, `:813`, `:848` |
| L-02 | 低 | 维护性 | 版本字符串散落在 10+ 处 | 全文件/README/CI |
| L-03 | 低 | 维护性 | 跨层数据是裸 tuple/dict，无类型契约 | `:629-780` |
| L-04 | 低 | CLI | `--quiet` 仍打印 3 行摘要 | `:2576-2668` |
| L-05 | 低 | 文档 | README 仍写 v6.0.5 与旧 sha256 | `README.md` |
| L-06 | 低 | 法务 | 仓库无 LICENSE，授权状态不明 | 仓库根目录 |

---

## 严重项详情

### C-01 重复包“主包”按字典序选择，可能删除原始包

**证据**

```python
# ntlg_lootgen.py:1008
identical = sorted(identical)
main_pkg, copies = identical[0], identical[1:]
```

实测（`/tmp/tlg_edge_dup`）：

```
主包: Delta 枪包 - 副本.zip
副本: Delta 枪包.zip
```

**影响**：用户在“是否移动到回收站”弹窗点“是”时，代码会删除 `copies`，即原始包；留下的“主包”是副本。回收站本身不可靠（见 C-03），因此可能直接永久丢失原包。

**建议**

1. 不自动决定主包；返回 `DuplicateGroup(candidates=[...])`，由 UI 让用户选择保留项。
2. 默认推荐不含 `副本`、`copy`、`backup`、`(1)` 的候选为主包，但必须展示理由。
3. 删除前展示完整路径、大小、修改时间、将保留/将删除清单。
4. 删除能力独立为 `TrashPort`，失败即中止，不做永久删除 fallback。

### C-02 旧解压模式删除源目录同名用户文件夹

**证据**

```python
# ntlg_lootgen.py:1105
extract_folder = os.path.join(package_dir, os.path.splitext(package_name)[0])
if os.path.exists(extract_folder):
    shutil.rmtree(extract_folder)
```

实测：`PackA.zip` + 用户 `PackA/IMPORTANT.txt` → 处理后 `PackA/` 整个消失。

**影响**：用户在整合包里同时保留 zip 和解压目录是常见操作；`--legacy-extract` 或内存解析回退会无提示删除用户文件夹。

**建议**：临时解压到 `tempfile.mkdtemp(prefix="tlg-extract-")`，处理完只删除该临时目录；禁止在源目录创建/删除同名目录。

### C-03 回收站失败静默退化为永久删除

**证据**

```python
# :1080
subprocess.run(['trash-put', file_path], capture_output=True, check=False)
return True          # 没有检查 returncode
...
except Exception:
    os.remove(file_path)   # 最终 fallback
```

macOS 的 `osascript` 同样未检查结果，`gio trash` 同样 `return True`。

**影响**：系统没有回收站工具、权限不足、文件被占用时，界面仍显示“已移动到回收站”，实际可能永久删除。

**建议**：删除端口返回明确结果；`trash` 失败必须返回错误并保留原文件；如需永久删除，必须作为单独的高危操作再次确认。

### C-04 数据包名/存档名可路径穿越

**证据**

`create_datapack` 直接拼接 `save_name` / `datapack_name`：

```python
datapack_path = os.path.join(saves_dir, save_name, "datapacks", datapack_name)
```

实测 `create_datapack('Save', '../../escape2')` 可写到 saves 根目录之外；绝对路径 `/tmp/...` 可直接写到任意位置。

**影响**：本地工具通常由用户自己输入，风险低于网络服务；但新前端会把输入通过 API 传递，若不做校验，任意路径写入会成为 API 安全问题。

**建议**：只允许 `[A-Za-z0-9._-]` 且不得为 `.`/`..`；解析后 `os.path.realpath(target)` 必须位于 `realpath(saves_root)` 下；API 层复用同一校验。

### C-05 输出非原子、失败留半成品、旧附表不清理

**证据**

- `json.dump` 直接写目标文件，没有临时文件 + `os.replace`。
- 主表、类型表、配件表、近战表分批写；中途异常已写入的文件不会回滚。
- `generate_type_loot_tables([])` 直接返回，不删除旧 `rifle.json` 等；实测旧文件仍在。
- 重跑时如果某类型这次没有枪，旧表仍会被游戏加载。

**影响**：用户可能得到“新主表 + 旧附表”的混合数据包，或半个 JSON 导致数据包加载失败；且没有 manifest 可判断哪些文件属于本次生成。

**建议**：任务级临时目录 + 成功后原子替换 + 生成 `manifest.json`；清理策略三选一并写入配置：`replace`（默认，删除旧产物）/`merge`/`keep`。

### C-06 `pack.mcmeta` 被无条件覆盖

**证据**

`create_datapack` 对已存在目录执行 `exist_ok=True`，然后无条件写：

```json
{"pack":{"pack_format":15,"description":"Tacz loot table，generated by NTLG Public v6"}}
```

实测把用户自定义的 `pack_format: 99` / `MY CUSTOM PACK` 覆盖。

**影响**：用户已有数据包的版本/描述被破坏，可能导致游戏不识别或用户配置丢失。

**建议**：新建才写默认 `pack.mcmeta`；已存在时读取、校验、仅补充缺失字段；如必须改，先备份并提示。

---

## 高优先级详情（摘要）

### H-01 缺少贴图的枪械不进入错误面板

`all_missing_texture_guns` 被收集并出现在摘要，但 `run_processing` 的展示循环遗漏它（`:2410-2418`）。用户看不到具体 ID。

**建议**：错误模型统一为 `Issue(code, severity, subject, message, source_pack, details)`；UI 按 code 分组渲染；`missing_texture` 必显示。

### H-02 配件不经过黑名单

`process_scanned_data` 的附件分支（`:700-735`）只解析 type，没有调用 `blacklist.matches`。README 只说枪/近战，但函数注释声称“任何 ID”，行为与文档不一致。

**建议**：先明确契约。若支持配件黑名单，则所有实体统一走 `BlacklistPort`；若不支持，删除误导性注释并在 UI 标注。

### H-03 BOM/行尾注释导致静默无类型

`parse_json_text` 的 fallback 只删除整行 `//`，不处理 BOM/行尾注释/块注释。实测 BOM 和 `{"type":"rifle" // inline}` 都得到 `gun_type=None`。

**建议**：读文件用 `utf-8-sig`；解析失败时记录 `Issue(code="json_parse_error", file=..., error=...)`，不要把“解析失败”与“没有 type 字段”混为一谈。

### H-04 GUI 与 CLI 不一致

GUI 做重复检测并可能删除，CLI 完全不做；GUI 枚举 `os.listdir` 未排序，CLI 用 `sorted`；GUI 有开关，CLI 总是生成四类表。升级后必须收敛到同一个 application service。

### H-05 停止按钮不取消任务

`stop_requested` 只在阶段边界检查；`ThreadPoolExecutor` 的 `with` 会等待所有 future。关闭窗口也不等待写入完成。

**建议**：引入 `CancellationToken`，每个包/文件读取检查；任务状态机支持 `cancelling`；写文件阶段不可硬中断，至少给出“正在完成当前文件”的明确状态。

### H-06 跨包重复 ID 不去重

两个包声明同一个 `namespace:id` 时，结果列表保留两份，生成的 pool 中有重复条目。没有冲突报告。

**建议**：在合并阶段检测 `id -> [packs]` 冲突；默认策略为“保留第一份 + 警告”，可选“合并/排除/中止”，并写入报告。

### H-07 `!namespace:*` 不生效

`BlacklistIndex` 的 `negations` 是 `set`，只做 `item_id in self.negations` 精确比较；`!ns:*` 永远不会匹配 `ns:item`。

**建议**：明确语法；如果要支持通配反选，解析为 `(namespace, wildcard)` 并在 `matches` 中先判断反选通配，再判断黑名单通配。当前文档不要暗示支持。

### H-08 整个命名空间缺失时静默无类型

如果枪械 `data/guns` 存在、但 `index/guns` 里完全没有对应 namespace，代码不会进入 `missing_texture_guns` 分支（因为 `namespace_inner in index_gun_types` 为假），枪械以 `gun_type=None` 进入主表，且无错误记录。

**建议**：区分 `missing_namespace` / `missing_index_entry` / `invalid_type` 三种情况。

### H-09 `.venv/`、`build/`、`dist/` 入库

迁移前 Git 跟踪 2,147 个文件，`.git` 39 MB；`.venv/bin/pip` shebang 指向旧绝对路径，迁移后失效。`build/*.toc` 保存旧路径，全部成为脏文件。

**建议**：更新 `.gitignore`，从索引移除生成物，保留工作区文件；CI 用干净环境重建。

### H-10 CI 只在 tag/手动触发

`.github/workflows/build.yml` 只有 `push: tags` 和 `workflow_dispatch`。日常 PR 不跑测试，未来多人/多阶段升级容易回归。

**建议**：增加 `pull_request` job：`ruff` + `mypy`（逐步）+ `tests/run_all.py` + 基线；tag job 再做打包和真实 exe 冒烟。

### H-11 异常吞掉，0 个包也可能“成功”

`parallel_extract_and_process` 捕获所有异常并返回空结果，`run_headless` 仍会创建数据包并打印完成；GUI 也会进入“处理完成”。用户可能得到空数据包却以为成功。

**建议**：定义 `BatchResult`，包含 `succeeded/failed/skipped` 计数；0 个包、0 个枪械、全部包失败要分别返回非成功状态；CLI 退出码区分“无输入”“部分失败”“全部失败”。

---

## 中优先级详情（摘要）

### M-01 “实时统计”不更新
聚合列表只在 `parallel_extract_and_process` 返回后赋值；`update_totals` 处理中读旧值。

### M-02 `.ZIP` 大小写
`file.endswith('.zip')` 与 `item.startswith('.')` 都是大小写敏感的；Windows 用户可能遇到 `.ZIP`。

### M-03 顺序不确定
GUI 包枚举没有排序；文件夹 `os.walk` 的顺序依赖文件系统。v6 只保证“包级提交顺序”，不保证包内条目顺序。

### M-04 未知配件/近战类型静默丢弃
未知 attachment type 不进入任何附表；未知 melee 没有类型概念，但同名/重复不检测。没有“未分类”输出或详细清单。

### M-05 开火模式启发式
`determine_fire_mode` 先用正则找 `AUTO/BURST/SEMI`，再退化到全文字符串搜索；如果 JSON 其他字段包含这些词，可能误判。

### M-06 弹药正则
- `extended_mag_ammo_amount` 只匹配数组第一个整数；
- 负数不匹配 `\d+`，会被当成“缺失”；
- 对象/字符串形式不识别；
- `min(extended, ammo)` 的语义是“取较小值”，需在契约中明确。

### M-07 启动 NRG 模态框
`__init__` 先 `_apply_nrg_settings(show_warning=True)`，再 `load_saves_list`；没有 Summit 时启动即弹窗。新用户看到的是“NRG 适配失败”，而不是“选择你的整合包目录”。

### M-08 lrtactical 第一个 jar
`jar_files[0]` 依赖 `os.listdir` 顺序；多版本共存时可能选错版本。

### M-09 秒级临时目录
`_lrtactical_temp_%H%M%S`，同一秒并发/重入会碰撞；且创建在 `mods/` 内，可能无写权限。

### M-10 zip 无上限
`zf.read(name)` 全量读入内存；`extractall` 无大小/压缩比限制。恶意/损坏 zip 可能 OOM 或填满磁盘。

### M-11 重复检测阻塞 UI
`find_duplicate_packages` 在 `start_processing` 主线程执行，包多时点击“开始”后界面无响应。

### M-12 固定窗口与硬编码样式
`900x700`、`minsize(900,700)`、Arial/Consolas、`#5ee5f7` 等；无 DPI 适配、无浅/深色主题、无 token。

### M-13 日志不可操作
纯 `ScrolledText`，没有过滤级别、按包折叠、搜索、复制全部、导出报告。

### M-14 两套构建参数
`build_exe.bat` 用 `--onefile --windowed --add-data`，`NTLG-v6.spec` 和 CI 用 spec；可能产出不同 hidden imports/图标/UPX 行为。

### M-15 无图标/版本资源/签名
`icon.ico` 不存在；exe 无 file version/product version；Windows SmartScreen 可能拦截。

### M-16 中英混排弹窗
Tk `messagebox` 按钮由系统语言决定；截图中出现 `Yes/No`。

### M-17 源目录不可选
`source_dir = get_relative_path("tacz")` 固定；用户必须把程序放到整合包目录。无最近路径/配置持久化。

---

## 低优先级详情（摘要）

- **L-01** 5 个死函数（见 5.4）。
- **L-02** 版本号散落；建议单一 `version.py` 或 `pyproject.toml` 注入。
- **L-03** 裸 tuple/dict 跨层；建议 `dataclass(frozen=True)` / `TypedDict`。
- **L-04** `--quiet` 仍打印初始化、摘要、完成 3 行；要么改名 `--no-progress`，要么真正静默。
- **L-05** README 下载版本/hash 与 tag 不一致。
- **L-06** 无 LICENSE；升级再分发前确认授权。

---

## 复现记录

见 [`EDGE_CASE_PROBES.md`](EDGE_CASE_PROBES.md)。所有破坏性实验都在 `/tmp/tlg_edge_*` 临时目录完成，没有触碰真实整合包。
