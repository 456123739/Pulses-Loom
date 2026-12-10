# Pulses Loom 升级路线图

- 基线：v6.0.6
- 目标：v7（UI 更换、前后端分离、功能拆分、新功能/页面）
- 原则：行为兼容优先；每个 Phase 可独立验收/回滚。

## Phase 0：审计与准备（本轮）

**目标**：搬移项目、理解现状、建立行为基线、完成架构/UI/任务规划；不改业务功能。

已完成：

- 项目从 `/home/admin/NS/ntlg-tacz-lootgen` 移至 `/home/admin/NS/Pulses Loom`；
- 创建 `upgrade/v7` 分支；
- 源码/测试/构建/打包审计；
- 真实 GUI 截图与 UI 审查；
- 行为契约、目标架构、ADR、UI 纲要、API 草案；
- `tests/baseline/` 语义基线（15 个产物）；
- `tests/run_all.py` 一键验证（后续补）；
- 仓库卫生计划（`.venv`/`build`/`dist` 去跟踪）；
- 风险清单与 40 项发现。

**验收**：`tests/run_all.py` 通过；文档齐全；旧软件行为未变。

## Phase 1：安全修复 + 领域层拆分（不改游戏输出）

**目标**：先封住数据安全问题，再把纯逻辑抽出来。

任务：

1. 修复 C-01 重复包主包选择：
   - 返回候选组，不自动删除；
   - 默认推荐原包；
   - 删除前预览 + 确认 + 可撤销。
2. 修复 C-02 同名目录删除：
   - 临时目录使用 `tempfile.mkdtemp`；
   - 禁止在源目录创建/删除同名目录。
3. 修复 C-03 回收站：
   - `TrashPort`，失败返回错误；
   - 删除永久 fallback。
4. 修复 C-04 路径穿越：
   - `PathGuard`，只允许安全名称；
   - CLI/GUI 共用。
5. 修复 C-05/C-06 输出事务：
   - staging + `os.replace`；
   - `pack.mcmeta` 只在新建时写；
   - 旧表清理策略。
6. 修复 H-01/H-02/H-03/H-06/H-07/H-08（可分批，但每批有测试）。
7. 抽 `domain/`：catalog、blacklist、parsing、loot、duplicates。
8. 新增单测：边界、错误路径、路径守卫、回收站 fake。
9. 保持旧 GUI/CLI 可运行；基线通过。

**验收**：

- `tests/run_all.py` 全绿；
- 新增安全测试覆盖每个 C 项；
- 输出与 v6.0.6 基线一致（除非显式行为变更）；
- 旧 GUI 仍可用。

**风险**：修复删除逻辑会影响用户流程；必须保留“保留所有包”选项。

## Phase 2：应用服务 + 本地 API

**状态（2026-12-11）**：基础已完成——`tlg.service.LootService`、`tlg.domain` 纯规则、
`tlg.jobs.JobManager`、`tlg.api.server`、service/API 契约测试；现代 GUI 的工作区读路径
和生成主路径已走服务。
**尚未完成**：完整 domain/application/infrastructure 分层仍有一部分在 core；FastAPI/Pydantic
未引入（以标准库替代）；settings/report 端点和 React 前端仍待后续。

**目标**：CLI 与 GUI 都调用同一 application service；提供可测试的本地 API。

任务：

1. `ScanService` / `DuplicateService` / `GenerateService` / `JobManager`。
2. 统一 `ScanResult` / `GenerationReport` / `Issue` 模型。
3. `PathGuard`、`OutputWriter`、`TrashPort` 适配器。
4. FastAPI：
   - health/system/workspace/saves/datapacks；
   - packs/scan、packs/duplicates；
   - jobs + SSE + cancel + report；
   - settings。
5. API 安全：token、Host、CORS、路径守卫。
6. CLI 改为调用 application，保留旧参数/退出码。
7. API 契约测试 + fixture + SSE 测试。

**验收**：

- CLI 输出与 v6 基线一致；
- API 在 fixture 上返回与 CLI 相同的 counts/files；
- 取消任务在 1s 内进入 `cancelled`；
- 删除 API 默认不执行，需显式确认。

## Phase 3：CustomTkinter 工作台 MVP

**目标**：覆盖旧 GUI 的全部功能，且体验明显更好；保持 Python 单运行时/离线。

任务：

- CustomTkinter 6.0.0（vendored）工作台；
- 三套 token：Ink / Frost / Celadon；
- 抬升卡片、按压主按钮、抽屉、toast、计数器；
- 目标/内容/状态/活动一屏布局；
- 高级设置抽屉、控制台抽屉；
- 真实枪包 E2E + Xvfb 截图对比；
- 空/加载/错误/禁用态；
- 键盘快捷键/对比度/窗口缩放检查。

**验收**：

- 旧 GUI 的每个开关/选项都有对应；
- 同一 fixture/真实枪包输出与基线一致；
- 1280×800 / 1024×720 / 200% 缩放可用；
- 无 emoji 结构图标；无 CDN 依赖；
- 三套主题可一键切换（`TLG_THEME`）。

## Phase 4：桌面壳与打包

**目标**：Windows 绿色 exe 默认使用新 UI，保留旧 GUI 回退。

任务：

- pywebview + Uvicorn 生命周期；
- 前端静态资源打包；
- WebView2 缺失 fallback 到浏览器；
- PyInstaller spec 更新；
- Windows CI 真机 exe 冒烟；
- 版本资源/图标/签名（如有证书）；
- 保留 `Pulses Loom-legacy.exe` 一个版本。

**验收**：

- Windows 10/11 双击可启动；
- 离线可用；
- 关闭窗口不留下进程/端口；
- 旧 exe 仍可交付；
- 安装包/绿色包 SHA256 发布。

## Phase 5：新功能与页面

按 backlog 优先级实施，建议顺序：

1. 枪包清单/重复解决器（Phase 3 已有基础）；
2. 扫描预检 + dry-run diff；
3. 报告导出/历史；
4. 预设/最近工作区；
5. TaCZ 版本兼容矩阵；
6. 增量扫描/缓存；
7. 批量任务；
8. 国际化/主题完善。

**验收**：每个功能有独立开关/页面、测试、文档；不破坏基线。

## Phase 6：清理与发布

- 删除死代码/旧 Tk 入口（保留 tag 可回退）；
- 统一版本/构建/文档；
- 更新 README/CHANGELOG；
- 发布 v7.0.0 + 迁移说明；
- 保留 v6.0.6 下载与校验值。

## 质量闸门（每个 Phase 必须）

1. `ruff check` 通过（Phase 1 起）。
2. `pytest` 单测/契约/集成通过。
3. `tests/baseline/check_baseline.py` 通过（除非显式行为变更）。
4. `tests/verify_all.py` 通过（GUI 可跳过的环境需明确）。
5. 构建产物冒烟。
6. 文档更新（行为/API/变更记录）。
7. 无新增未处理 `except Exception` 吞错。
8. 无路径穿越/永久删除 fallback。

## 里程碑

| 里程碑 | 内容 | 退出条件 |
| --- | --- | --- |
| M0 | 审计/基线 | 本轮文档 + baseline PASS |
| M1 | 安全 + 领域层 | C 项全修，baseline PASS |
| M2 | API | CLI 与 API 同源，契约测试 PASS |
| M3 | React MVP | 功能对齐，E2E PASS |
| M4 | 桌面发布 | Windows exe 冒烟 PASS |
| M5 | v7 | 新功能验收，旧版可回退 |
