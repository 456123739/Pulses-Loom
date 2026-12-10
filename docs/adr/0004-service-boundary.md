# ADR-0004：后端服务门面与本地 API 边界

- 状态：已采用（Phase 1 基础，2026-12-11）
- 关联：ADR-0001、ADR-0002、`docs/architecture/TARGET_ARCHITECTURE.md`

## 背景

Pulses Loom 的 v6 业务核心仍在 `ntlg_lootgen.py`，旧 UI 直接调用模块级函数和
控制器方法。为了后续功能拆分、新页面、自动化与可测试性，需要一个不依赖 Tk
的稳定边界，同时不能改变游戏输出契约。

## 决策

1. 新增 `tlg.service.LootService`：
   - 负责工作区、存档/数据包、枪包枚举、重复包、扫描、生成；
   - 不导入 Tkinter，不持有窗口/控件状态；
   - 通过构造参数接收 core（默认加载 `ntlg_lootgen`），便于注入 fake core。
2. 新增 `tlg.jobs.JobManager`：线程任务、状态快照、取消信号。
3. 新增 `tlg.api.server`：标准库 `ThreadingHTTPServer`，只绑定回环地址；
   `/health` 免 token，其余端点要求 Bearer token，并校验 Host。
4. 现代 UI 的读路径（工作区、存档、数据包、枪包枚举、输出路径）改走
   `LootService`；旧 v6 生成调用保留为兼容适配，后续再迁移到
   `GenerateService`。
5. 生成 API 的 `POST /jobs` 与桌面生成共用同一个 `LootService.generate`；
   `cancel` 通过 `cancel_check` 在包边界取消未开始的 futures。

## 非目标

- 本阶段不引入 FastAPI/Pydantic/Uvicorn，不增加运行时依赖；
- 本阶段不构建 React/pywebview 前端；
- 不改变删除、输出路径、JSON、NBT、权重与 `rolls`；
- 不把整个 monolith 一次性搬走；旧入口继续可用、可回滚。

## 后果

- `tlg` 包可被 CLI/API/测试复用，UI 与后端可分别测试；
- `SAVES_ROOT_OVERRIDE` 仍是 core 的进程级全局，服务文档明确单实例约束；
- 后续将 `LootService` 内部实现替换为 domain/application 拆分时，API/UI 契约保持不变。
