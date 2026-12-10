# Pulses Loom 升级 Backlog

优先级：P0 = 阻断升级/数据安全；P1 = 核心体验/架构；P2 = 增强；P3 = 以后。

## Epic A：安全与数据完整性（P0）

| ID | 任务 | 验收 |
| --- | --- | --- |
| A-01 | 重复包候选组，不自动删除 | 用户明确选择保留项；默认推荐原包；有测试 |
| A-02 | 回收站端口，失败不永久删除 | fake trash 失败时文件仍在；UI 显示失败 |
| A-03 | 临时解压目录隔离 | `PackA.zip` + `PackA/` 不删除用户目录 |
| A-04 | 路径守卫 | `../`/绝对路径/符号链接逃逸被拒 |
| A-05 | 原子输出 + manifest | 中途失败不覆盖正式目录；manifest 可校验 |
| A-06 | `pack.mcmeta` 保留 | 已有自定义字段不被覆盖 |
| A-07 | 旧表清理策略 | replace/merge/keep 可选，默认 replace |
| A-08 | 重复 ID 冲突报告 | 冲突列表 + 策略；不静默重复 |

## Epic B：领域层拆分（P1）

| ID | 任务 | 验收 |
| --- | --- | --- |
| B-01 | `domain/catalog.py` | 常量单一来源；单测 |
| B-02 | `domain/blacklist.py` | 精确/通配/反选语义测试 |
| B-03 | `domain/parsing.py` | BOM/注释/异常输入测试 |
| B-04 | `domain/loot.py` | 纯函数生成 JSON；快照测试 |
| B-05 | `domain/duplicates.py` | 纯比较；不删除 |
| B-06 | `application/scan_service.py` | 扫描结果模型；无 UI 依赖 |
| B-07 | `application/generate_service.py` | 统一 GUI/CLI 生成 |
| B-08 | `application/job_manager.py` | 状态机/取消/事件 |
| B-09 | `infrastructure/packs.py` | zip/folder reader；内存测试 |
| B-10 | `infrastructure/filesystem.py` | atomic writer/path guard |
| B-11 | `infrastructure/trash.py` | 平台实现 + fake |

## Epic C：本地 API（P1）

| ID | 任务 | 验收 |
| --- | --- | --- |
| C-01 | FastAPI app + health/system | OpenAPI 可生成 |
| C-02 | workspace/saves/datapacks | 校验/错误码 |
| C-03 | packs/scan + duplicates | 只读，不删除 |
| C-04 | jobs + SSE + cancel | 断线重连、取消 1s 内 |
| C-05 | report + export | JSON/Markdown |
| C-06 | token/Host/CORS/PathGuard | 安全测试 |
| C-07 | CLI 兼容层 | 旧参数/退出码 |

## Epic D：CustomTkinter UI（P1）

| ID | 任务 | 验收 |
| --- | --- | --- |
| D-01 | 设计 token + 三主题 | Ink/Frost/Celadon 可切换、对比度通过 |
| D-02 | App shell / rail / 工作台 | 键盘/缩放 |
| D-03 | 工作区/目标卡 | 选择/预检 |
| D-04 | 枪包清单 | 表格/筛选/详情（后续页面） |
| D-05 | 重复解决器 | 候选选择/预览/确认 |
| D-06 | 生成页 | 所有旧选项；主 CTA 首屏 |
| D-07 | 任务状态/活动 | 进度/事件/取消 |
| D-08 | 报告/问题 | 筛选/导出 |
| D-09 | 设置/关于 | 持久化/版本 |
| D-10 | 真实枪包 GUI E2E + Xvfb 截图 | 全流程 |

## Epic E：新功能（P2）

| ID | 功能 | 价值 | 依赖 |
| --- | --- | --- | --- |
| E-01 | 枪包清单 + 类型分布 | 先看清再生成 | B/C/D |
| E-02 | dry-run + diff 预览 | 避免覆盖/误删 | A-05 |
| E-03 | 报告历史 | 可追溯 | C-05 |
| E-04 | 预设（整合包/服务器） | 一键复用 | D-09 |
| E-05 | 最近工作区 | 减少重复选择 | D-03 |
| E-06 | TaCZ 版本兼容矩阵 | 适配新类型 | B-01 |
| E-07 | 增量扫描/缓存 | 大包提速 | B-06 |
| E-08 | 批量任务 | 多存档生成 | C-04 |
| E-09 | 国际化（中/英） | 扩大用户 | D-01 |
| E-10 | 报告导出 CSV/Markdown | 分享/排错 | C-05 |
| E-11 | 打开输出目录/复制摘要 | 日常效率 | D-07 |
| E-12 | 插件/自定义生成器 | 长期扩展 | B-04 |

## Epic F：构建/发布（P1）

| ID | 任务 | 验收 |
| --- | --- | --- |
| F-01 | CI PR 门禁 | lint + test + baseline |
| F-02 | 单一构建入口 | bat/sh/spec 一致 |
| F-03 | 版本单一来源 | UI/exe/pack.mcmeta 一致 |
| F-04 | 图标/版本资源 | Windows 属性可见 |
| F-05 | 离线资源打包 | 字体/图标/前端无 CDN |
| F-06 | SHA256/构建 provenance | Release 附带 |
| F-07 | 旧版回退包 | `Pulses Loom-legacy.exe` |

## 明确不做（本轮/近期）

- 云端账号/同步；
- 自动修改模组 jar；
- 未确认就删除源文件；
- 非 TaCZ 战利品体系；
- 自动上传用户数据/遥测。

## 建议的首批 10 个任务

1. A-01 重复包候选组（先只读，不删除）。
2. A-02 回收站端口 + fake。
3. A-03 临时目录隔离。
4. A-04 PathGuard。
5. A-05 原子输出 + manifest。
6. A-06 pack.mcmeta 保留。
7. B-01/B-02/B-03 纯领域抽取。
8. B-06/B-07 统一扫描/生成服务。
9. C-01/C-03 只读 API。
10. D-01/D-02 前端壳 + token。
