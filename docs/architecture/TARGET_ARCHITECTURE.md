# Pulses Loom 目标架构（v7 升级蓝图）

状态：**Phase 1 基础已实现（2026-12-11）**。已落地 `tlg.service`（UI 无关应用门面）、
`tlg.api.server`（标准库本地 API）、`tlg.jobs`（任务/取消）、`tlg.domain`（catalog/parsing/blacklist/loot 纯规则）与契约测试；现代 GUI 生成路径也已走 `LootService`；React/pywebview
仍作为后续可选前端，不阻塞当前 CustomTkinter 客户端。本文保留完整目标蓝图。

## 1. 设计目标

1. **行为不变**：先拆结构，不改游戏输出；用 `tests/baseline/` 做闸门。
2. **前后端分离**：领域/应用逻辑只暴露稳定的本地 API；UI 可独立开发、测试、替换。
3. **UI 库更换**：Tkinter → React + TypeScript + Tailwind + Radix/shadcn；桌面壳用 pywebview。
4. **功能拆分**：扫描、冲突检测、战利品生成、删除、配置、报告各自独立；新功能可插拔。
5. **本地优先 / 离线可用**：不依赖云端、不要求用户安装 Node、不默认联网。
6. **可测试**：领域层无 UI/文件系统依赖；API 有契约测试；端到端有 fixture。
7. **可回滚**：旧 GUI/CLI 在迁移期保留，新 UI 出问题可切回。
8. **安全默认**：删除必须可撤销；路径必须受限；API 只监听 localhost。

## 2. 技术选型

| 层 | 选型 | 理由 |
| --- | --- | --- |
| 领域/应用 | Python 3.11，标准库 + `dataclasses` | 复用现有逻辑，零运行时依赖 |
| API | FastAPI + Pydantic v2 + Uvicorn | 类型化、OpenAPI 自动生成、SSE 简单 |
| 任务 | `ThreadPoolExecutor` + 自建 JobManager | 现有 CPU/IO 混合；无需 Celery/Redis |
| 桌面 UI | CustomTkinter 6.0.0（vendored） | 用户指定；单 Python 运行时、离线、保留 exe 绿色版 |
| 主题/组件 | `tlg_ui/theme.py` + `tlg_ui/components.py` | 三套 token、抬升卡片、抽屉、toast |
| UI 入口 | `tlg_ui/modern_gui.py` | 与业务控制器分离，可独立测试 |
| 业务/应用层 | Python application services | 先复用 v6 控制器，逐步抽出 domain/application |
| 本地 API（可选） | FastAPI + Pydantic v2 | 为未来 Web/自动化提供接口，不是当前 UI 前置条件 |
| 打包 | PyInstaller onefile | 延续现有交付方式；vendor customtkinter data |
| 测试 | pytest（后续） + 现有 stdlib 回归 + Xvfb GUI | 基线/真实枪包/GUI E2E |
| 代码质量 | Ruff + mypy（逐步） | 快速、低配置 |

> 当前方向是 **CustomTkinter 桌面 UI + 分层业务核心 + 本地 API**。`tlg.service`
> 已成为 UI/API/测试共用的门面；React/pywebview 是后续可选的第二客户端，不阻塞本次升级。

## 3. 逻辑架构

```
┌────────────────────────────────────────────────────────────────────┐
│ Desktop Shell (pywebview)                                          │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │ React SPA (Vite build -> static assets)                      │  │
│  │  Pages: Welcome / Source / Inventory / Generate / Job /      │  │
│  │         Report / Settings / About                            │  │
│  └───────────────────────────┬──────────────────────────────────┘  │
│                              │ HTTP + SSE (127.0.0.1, token)       │
│  ┌───────────────────────────▼──────────────────────────────────┐  │
│  │ FastAPI local server                                        │  │
│  │  Routers: workspace, packs, jobs, reports, settings, system  │  │
│  └───────────────────────────┬──────────────────────────────────┘  │
│                              │                                    │
│  ┌───────────────────────────▼──────────────────────────────────┐  │
│  │ Application services                                        │  │
│  │  WorkspaceService / ScanService / DuplicateService /        │  │
│  │  GenerateService / JobManager / ReportService               │  │
│  └───────────────────────────┬──────────────────────────────────┘  │
│                              │                                    │
│  ┌───────────────────────────▼──────────────────────────────────┐  │
│  │ Domain (pure Python)                                        │  │
│  │  models, type catalog, blacklist, ammo/fire mode rules,     │  │
│  │  loot table builders, conflict detection                    │  │
│  └───────────────────────────┬──────────────────────────────────┘  │
│                              │ ports                              │
│  ┌───────────────────────────▼──────────────────────────────────┐  │
│  │ Infrastructure adapters                                     │  │
│  │  ZipPackReader / FolderPackReader / FileSystemWriter /      │  │
│  │  TrashService / JsonConfigStore / OpenPathService           │  │
│  └──────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────┘
```

### 依赖规则

```
frontend -> API -> application -> domain
                         |
                         v
                   infrastructure (implements ports)
```

- `domain` 不导入 `fastapi`、`tkinter`、`webview`、`os`（除纯路径值对象）。
- `application` 只依赖 domain + ports 接口。
- `infrastructure` 实现 ports，可替换（zip/文件夹、真实回收站/内存回收站）。
- `api` 只做 HTTP 映射、校验、序列化，不含业务规则。
- 旧 `ntlg_lootgen.py` 在迁移期作为 `legacy` 入口，内部逐步改为调用 application。

## 4. 目标目录

```
Pulses Loom/
├── pyproject.toml
├── README.md
├── src/
│   └── tlg/
│       ├── __init__.py
│       ├── version.py
│       ├── domain/
│       │   ├── models.py          # GunRecord, AttachmentRecord, MeleeRecord...
│       │   ├── catalog.py         # GUN_TYPES, ATTACHMENT_TYPES, rolls
│       │   ├── blacklist.py       # BlacklistPattern / BlacklistIndex
│       │   ├── parsing.py         # ammo/fire mode/json 容错
│       │   ├── loot.py            # 生成 loot table 的纯函数
│       │   ├── duplicates.py      # 纯比较逻辑（不删除）
│       │   └── errors.py          # Issue / IssueCode
│       ├── application/
│       │   ├── ports.py           # PackReader, Writer, TrashPort, Clock...
│       │   ├── scan_service.py
│       │   ├── duplicate_service.py
│       │   ├── generate_service.py
│       │   ├── job_manager.py
│       │   └── report_service.py
│       ├── infrastructure/
│       │   ├── packs.py           # zip/folder reader
│       │   ├── filesystem.py      # atomic writer, path guard
│       │   ├── trash.py           # platform trash, no permanent fallback
│       │   ├── config.py          # JSON config
│       │   └── opener.py
│       ├── api/
│       │   ├── app.py
│       │   ├── deps.py
│       │   ├── security.py
│       │   └── routers/
│       ├── desktop/
│       │   ├── main.py            # pywebview + uvicorn lifecycle
│       │   └── web/               # built frontend copied here
│       └── cli/
│           └── main.py            # 兼容旧参数的 CLI
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── app/
│   │   ├── pages/
│   │   ├── components/
│   │   ├── features/
│   │   ├── lib/api/
│   │   ├── styles/tokens.css
│   │   └── test/
│   └── e2e/
├── tests/
│   ├── unit/
│   ├── contract/
│   ├── integration/
│   ├── e2e/
│   ├── baseline/
│   └── fixture/
├── docs/
└── legacy/
    └── ntlg_lootgen_v6.py        # 只读对照（迁移完成后）
```

迁移期可以保留根目录 `ntlg_lootgen.py` 不动，新增 `src/tlg/` 并行开发；等基线全绿再切换入口。**不要**一次性把 2,698 行全部搬走。

## 5. 领域模型（建议）

```python
@dataclass(frozen=True)
class GunRecord:
    id: str                  # namespace:gun_id
    namespace: str
    gun_id: str
    gun_type: str | None
    ammo_amount: int | None
    fire_mode: str
    source_pack: str
    issues: tuple[Issue, ...] = ()

@dataclass(frozen=True)
class AttachmentRecord:
    id: str
    attachment_type: str | None
    source_pack: str

@dataclass(frozen=True)
class MeleeRecord:
    id: str
    source_pack: str

@dataclass(frozen=True)
class ScanResult:
    pack: str
    guns: tuple[GunRecord, ...]
    attachments: tuple[AttachmentRecord, ...]
    melees: tuple[MeleeRecord, ...]
    issues: tuple[Issue, ...]

@dataclass(frozen=True)
class GenerationOptions:
    include_main: bool = True
    include_types: bool = True
    include_attachments: bool = True
    include_melee: bool = True
    lrtactical: bool = True
    threads: int = 4
    duplicate_policy: Literal["keep", "exclude", "ask"] = "ask"
    stale_policy: Literal["replace", "merge", "keep"] = "replace"

@dataclass(frozen=True)
class GenerationReport:
    job_id: str
    counts: dict[str, int]
    by_type: dict[str, int]
    issues: tuple[Issue, ...]
    files: tuple[OutputFile, ...]
    started_at: datetime
    finished_at: datetime
```

`Issue` 统一错误模型：

```python
@dataclass(frozen=True)
class Issue:
    code: str          # json_parse_error / missing_index / invalid_type / ...
    severity: Literal["info", "warning", "error"]
    subject: str       # gun id / file path
    message: str
    pack: str | None
    details: dict[str, Any] = field(default_factory=dict)
```

UI 不再根据中文文案前缀判断错误级别。

## 6. 端口（Ports）

```python
class PackReader(Protocol):
    def list_entries(self, path: Path) -> Iterable[PackEntry]: ...
    def read_text(self, path: Path, entry: PackEntry) -> str: ...

class OutputWriter(Protocol):
    def stage(self, relative: str, payload: dict) -> None: ...
    def commit(self) -> tuple[OutputFile, ...]: ...
    def abort(self) -> None: ...

class TrashPort(Protocol):
    def move(self, path: Path) -> TrashResult: ...   # 绝不 fallback 到永久删除

class PathGuard(Protocol):
    def resolve_under(self, root: Path, name: str) -> Path: ...

class Clock(Protocol):
    def now(self) -> datetime: ...

class EventSink(Protocol):
    def emit(self, event: JobEvent) -> None: ...
```

这些端口让测试可以注入内存 reader/writer/trash，不需要真实文件系统，也不需要 GUI。

## 7. 作业模型

### 状态机

```
queued -> preflighting -> running -> succeeded
                    |         |-> cancelling -> cancelled
                    |         |-> failed
                    |-> failed
```

### 事件

`GET /api/v1/jobs/{id}/events` 返回 SSE：

```json
{"type":"job.started","job_id":"...","ts":"..."}
{"type":"stage.changed","stage":"scan","progress":{"done":3,"total":12}}
{"type":"pack.scanned","pack":"packA.zip","guns":42}
{"type":"issue","code":"json_parse_error","subject":"packA:foo","message":"..."}
{"type":"job.finished","status":"succeeded","report_id":"..."}
```

前端用 `EventSource` 或 fetch stream；断线重连从 `Last-Event-ID` 恢复。

### 取消

- `POST /api/v1/jobs/{id}/cancel` 设置 `CancellationToken`；
- 扫描/读取每个文件前检查；写入阶段完成当前文件后停止；
- UI 显示 `cancelling`，不假装已停止；
- 关闭窗口时先取消并等待（有超时），不直接 `destroy`。

## 8. API 草案

完整 OpenAPI 见 [`../api/openapi.yaml`](../api/openapi.yaml)。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查 |
| GET | `/api/v1/system/info` | 版本、运行时、平台、数据目录 |
| POST | `/api/v1/workspace/open` | 选择/校验整合包根目录 |
| GET | `/api/v1/workspace` | 当前工作区 |
| GET | `/api/v1/saves` | 存档列表 |
| GET | `/api/v1/saves/{save}/datapacks` | 数据包列表 |
| POST | `/api/v1/datapacks` | 创建数据包（校验名称） |
| POST | `/api/v1/packs/scan` | 只扫描不生成（返回 inventory/issues） |
| POST | `/api/v1/packs/duplicates` | 重复检测（只返回分组，不删除） |
| POST | `/api/v1/jobs` | 创建生成任务 |
| GET | `/api/v1/jobs/{id}` | 任务快照 |
| GET | `/api/v1/jobs/{id}/events` | SSE 事件 |
| POST | `/api/v1/jobs/{id}/cancel` | 取消 |
| GET | `/api/v1/jobs/{id}/report` | 详细报告 |
| POST | `/api/v1/reveal` | 在资源管理器中打开路径（白名单） |
| GET | `/api/v1/settings` | 读取设置 |
| PUT | `/api/v1/settings` | 更新设置 |

设计约束：

- 所有路径参数只接受 ID 或受控相对路径，不接受任意绝对路径。
- `POST /packs/duplicates` 只返回 `DuplicateGroup`，不执行删除；删除是单独的高危命令（可先不做）。
- 生成任务创建后立即返回 `job_id`，不阻塞 HTTP。
- 报告包含完整 `issues`、按包统计、产物清单与哈希。

## 9. 本地 API 安全

1. 只绑定 `127.0.0.1`，端口 `0`（系统分配）。
2. 启动时生成 256-bit 随机 token；桌面壳把 token 注入前端（`window.__TLG_TOKEN__` 或内存），API 校验 `Authorization: Bearer`。
3. 校验 `Host` 为 `127.0.0.1:<port>` / `localhost:<port>`，防 DNS rebinding。
4. CORS 默认不允许跨源；开发模式单独配置 Vite origin。
5. 所有文件操作走 `PathGuard`，拒绝 `..`、绝对路径、符号链接逃逸。
6. 不在 API 返回任意文件内容；只返回工作区内的受控资源。
7. 任务输出目录只允许在 `saves/` 下。
8. 关闭时使 token 失效。

这些是“本地服务”也必须做的，因为浏览器里的任意网页都可能尝试访问 localhost。

## 10. 输出事务

```
1. 预检：路径、权限、磁盘空间、pack.mcmeta
2. 写入 <datapack>/.tlg-staging-<job_id>/
3. 生成 manifest.json（本次文件、哈希、计数、版本）
4. 校验所有 JSON 可解析
5. 按 stale_policy 处理旧文件
6. os.replace 原子替换每个目标文件（同盘）
7. 删除 staging
8. 返回 report
```

失败时保留 staging 供诊断，但**不覆盖**正式目录；UI 显示失败阶段与日志路径。

## 11. 前端信息架构

| 页面 | 目标 | 关键组件 |
| --- | --- | --- |
当前 v1 单页工作台已覆盖：目标/内容/运行状态/最近活动/高级抽屉/控制台抽屉。后续可拆为：

| 页面 | 目标 | 关键组件 |
| --- | --- | --- |
| 工作区 | 选择整合包目录、预检 | `WorkspacePicker` |
| 枪包清单 | 包/类型/重复/补充总览 | `PackTable`、`DuplicatePanel` |
| 生成 | 目标/开关/高级 | `GenerateForm`、`RaisedButton` |
| 任务/报告 | 实时进度、Issue、导出 | `JobProgress`、`IssueTable` |
| 设置/关于 | 主题、默认值、版本 | `ThemePicker`、`AboutCard` |

详见 [`UI_UX_BRIEF.md`](UI_UX_BRIEF.md)。

## 12. 迁移策略

### Phase 1：安全修复 + 领域层

- 先修 C-01/C-02/C-03/C-04/C-05/C-06；
- 把纯函数（catalog、blacklist、ammo/fire mode、loot builders）抽到 `domain`；
- 用 `tests/baseline/` 和新增单测锁定行为；
- 旧 GUI 仍调用旧函数，确保可回滚。

### Phase 2：应用服务 + API

- 抽出 `ScanService`、`GenerateService`、`JobManager`；
- CLI 改为调用 application（保持参数/输出兼容）；
- FastAPI 包装 application，先不做新 UI；
- API 契约测试用 fixture。

### Phase 3：CustomTkinter 工作台

- 目标/内容/状态/活动一屏工作台；
- 高级设置与控制台改为右侧抽屉；
- 三套主题（Ink/Frost/Celadon）与真实枪包 E2E；
- 与旧 Tk GUI 并行，通过启动参数/环境变量切换。

### Phase 4：桌面壳与打包

- pywebview + Uvicorn 生命周期；
- PyInstaller 打包静态资源；
- Windows 真实 exe 冒烟；
- 保留 `--legacy-gui` 回退一个版本。

### Phase 5：新功能

- 增量扫描/缓存、预设、TaCZ 版本适配、对比/预览、批量任务等（见 backlog）。

## 13. 关键决策记录

- [ADR-0001：前端与 UI 库](../adr/0001-frontend-stack.md)
- [ADR-0002：本地 API 安全模型](../adr/0002-local-api-security.md)
- [ADR-0003：行为兼容与迁移策略](../adr/0003-backward-compatibility.md)

## 14. 非目标（本轮/近期不做）

- 云端同步、账号系统、多人协作；
- 自动修改游戏模组文件；
- 在没有用户确认的情况下删除任何源文件；
- 支持非 TaCZ 的战利品体系；
- 重写游戏内数据格式。
