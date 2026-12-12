# Windows 实机 UI 自动化证据

- 工作流：`.github/workflows/windows-ui.yml`
- Runner：GitHub Actions `windows-latest`（1024×768 桌面）
- 最近成功运行：`48973280461`、`48973271093`（连续两次手动）、`48973656606`（v1.2.3 tag）
- 产物 artifact：`Pulses-Loom-windows-ui-evidence`

## 真实输入

`tests/windows/ui_automation.py` 使用 Win32 `SetCursorPos` / `mouse_event`，
不是直接调用控件 API：

1. 启动打包后的 `Pulses-Loom.exe`，按窗口标题定位 PyInstaller 子进程窗口；
2. 真实拖动标题栏，窗口 `(10,10)` → `(16,42)`；
3. 点击「枪包清单」并高频截图；
4. 点击「开始生成」，真实扫描 fixture 并**校验落盘 15 个 JSON**；
5. 按 UI 探针给出的真实控件坐标点击侧边栏「设置」，**断言设置页已打开**；
6. 点击「工作台」，**断言已返回工作台**。

## 测试专用探针

设置 `PULSES_LOOM_UI_TEST=1` 时，应用会在运行目录写出 `ui_probe.json`：

```json
{
  "nav": {"工作台": [0.015, 0.1167], "日志": [...], "帮助": [...], "设置": [0.015, 0.259]},
  "settings_open": false,
  "theme": "ink",
  "status": "等待开始",
  "processing": false,
  "window": [x, y, w, h]
}
```

坐标是**客户区比例**（不是屏幕像素），避免 Tk 与 Win32 的 DPI 单位差异导致点击偏移。
生产运行不会写这个文件；本地由 `tests/ui_probe_contract.py` 覆盖。

## 截图

- `audit/windows-ui-v1.2.3-idle.png`：工作台初始状态
- `audit/windows-ui-v1.2.3-complete.png`：真实生成完成（11 / 7 / 2，100%）
- `audit/windows-ui-v1.2.3-settings.png`：设置页（经断言确认已打开）
- `audit/windows-ui-v1.2.3-contact-sheet.png`：高频帧联系表
- `audit/windows-ui-v1.2.3-report.json`：屏幕、窗口、帧数、产物数、断言结果

## 结果

```json
{
  "screen": [1024, 768],
  "frames": {"inventory": 10, "run": 33, "settings": 10},
  "run_unique_frames": 7,
  "outputs": 15,
  "settings_opened": true,
  "back_to_workbench": true,
  "drag": {"before": [10, 10], "after": [16, 42], "moved": true},
  "status": "passed"
}
```

说明：断言包含“设置页已打开 / 已返回工作台 / 15 个产物 / 进程存活”，不再是单纯“画面有变化”。
Windows 1024×768 桌面下工作台与设置页均完整可用；125% / 150% 缩放的物理像素观感仍需目标机器目视确认。
