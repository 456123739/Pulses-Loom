# Pulses Loom Local API

状态：**Phase 1 基础实现**（标准库 HTTP，无需 FastAPI/Node）。

`tlg.api.server` 与桌面 UI 共用 `tlg.service.LootService`。服务默认只监听
`127.0.0.1`，除 `/health` 外要求 Bearer token。

## 启动

```bash
python pulses_loom.py --serve --port 8765 --token dev-token
# 或指定工作区
python pulses_loom.py --serve --port 8765 --token dev-token \
  --source /path/to/integration/tacz \
  --saves-root /path/to/integration/saves
```

## 已实现端点

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 健康检查，无需 token |
| GET | `/api/v1/system/info` | 版本/工作区/API 信息 |
| GET | `/api/v1/workspace` | 当前工作区快照 |
| POST | `/api/v1/workspace/open` | `{"path":"<整合包根目录>"}` |
| GET | `/api/v1/saves` | 存档列表 |
| GET | `/api/v1/saves/{save}/datapacks` | 数据包列表 |
| POST | `/api/v1/datapacks` | `{"save":"Summit","name":"..."}` |
| GET | `/api/v1/packs` | 枪包枚举 |
| POST | `/api/v1/packs/scan` | 只扫描，不写输出 |
| POST | `/api/v1/packs/duplicates` | 重复包只返回候选组，不删除 |
| POST | `/api/v1/jobs` | 创建生成任务，返回 202 |
| GET | `/api/v1/jobs/{id}` | 任务快照 |
| POST | `/api/v1/jobs/{id}/cancel` | 请求取消 |

## 示例

```bash
curl -s -H 'Authorization: Bearer dev-token' \
  http://127.0.0.1:8765/api/v1/workspace

curl -s -X POST -H 'Authorization: Bearer dev-token' \
  -H 'Content-Type: application/json' \
  -d '{"save":"Summit","datapack":"nrg_maincontrol","threads":4}' \
  http://127.0.0.1:8765/api/v1/jobs
```

`docs/api/openapi.yaml` 是完整目标契约；当前实现覆盖其中工作区/扫描/任务主路径，
尚未实现的 settings/report 等端点会返回 404，后续阶段补齐。
