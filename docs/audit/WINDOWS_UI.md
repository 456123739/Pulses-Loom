# Windows 实机 UI 自动化证据

- 工作流：`.github/workflows/windows-ui.yml`
- Runner：GitHub Actions `windows-latest`（1024×768 桌面）
- 最近成功运行：`49682705521`（标签 `v1.5.0`，提交 `739fcde`）
- 产物 artifact：`Pulses-Loom-windows-ui-evidence`
- 关键证据：`audit/windows-ui-v1.5.0-idle.png`、`-log.png`、`-issues.png`、`-report.json`（完整高频帧在该运行的 CI artifact）

## 真实输入

`tests/windows/ui_automation.py` 使用 Win32 `SetCursorPos` / `mouse_event`，
不是直接调用控件 API：

1. 启动打包后的 `Pulses-Loom.exe`，按窗口标题定位 PyInstaller 子进程窗口；
2. 真实拖动标题栏，窗口 `(10,10)` → `(16,42)`；
3. 点击「枪包清单」并高频截图；
4. 点击「开始生成」，真实扫描 fixture 并**校验落盘 15 个 JSON**；
5. 按 UI 探针给出的真实控件坐标点击「设置」，**断言设置页已打开**；
6. 点击「工作台」，断言已返回；
7. 点击「运行日志」「问题」，分别断言探针 `page` 已切换到对应页面并保存截图；
8. 最后回到工作台，保存产物完成状态。

这一步同时覆盖了 v1.5.0 的两个新页面、顶部导航坐标与真实点击后的页面状态。

## 其他原生 Windows 验证

同一个 workflow 在 Windows Tk 上额外运行：

- `tests/display_font_contract.py`：随包楷书 `Pulses Kai Display` 通过
  `AddFontResourceExW(..., FR_PRIVATE)` 注册，并在 Tk 字体列表中可见；**通过**。
- `tests/duplicate_flow_smoke.py`：重复包决策流程与截图；**通过**。
- `tests/issue_board_smoke.py`：问题卡片 2 列/单列、外层滚动与滚动条按需显示；**通过**。
  Windows 字体度量下卡片能放下更多行，因此测试样本使用 40 条弹药错误保证真实纵向溢出。

## 测试专用探针

设置 `PULSES_LOOM_UI_TEST=1` 时，应用会在运行目录写出 `ui_probe.json`：

```text
{
  "nav": {"工作台": [...], "日志": [...], "问题": [...], "设置": [...]},
  "settings_open": false,
  "page": "workbench",
  "theme": "ink",
  "status": "等待开始",
  "processing": false,
  "window": [x, y, w, h]
}
```

坐标是**客户区比例**（不是屏幕像素），避免 Tk 与 Win32 的 DPI 单位差异导致点击偏移。
生产运行不会写这个文件；本地由 `tests/ui_probe_contract.py` 覆盖。

## 截图

完整 artifact 解压后的文件名如下（仓库只提关键帧）：

- `01-idle.png`：工作台初始状态
- `02-dragged.png`：真实拖动标题栏之后
- `03-inventory.png`：枪包清单抽屉
- `04-after-run.png` / `05-final.png`：真实生成完成
- `06-settings.png` / `07-back-workbench.png`：设置页与返回
- `08-log.png`：运行日志页（首次以独立页面出现）
- `09-issues.png`：问题页（首次以独立页面出现）
- `10-outputs.png`：产物完成状态
- `contact-sheet.png`：运行过程高频帧联系表
- `frames/`：inventory / run / settings / 日志 / 问题各段的连续帧
- `report.json`：屏幕、窗口、帧数、产物数、页面断言结果
- `duplicate-*.png`、`dialog-probe.json`：重复包决策原生 Tk 验证
- `issue-board.png`：问题卡片布局原生 Windows 截图

仓库中可直接查看的关键帧：

- `audit/windows-ui-v1.5.0-idle.png`
- `audit/windows-ui-v1.5.0-log.png`
- `audit/windows-ui-v1.5.0-issues.png`
- `audit/windows-ui-v1.5.0-report.json`

## 结果

```json
{
  "screen": [1024, 768],
  "frames": {"inventory": 10, "run": 34, "settings": 10, "08-log": 10, "09-issues": 10},
  "run_unique_frames": 5,
  "outputs": 15,
  "process_alive": true,
  "drag": {"moved": true, "before": [10, 10], "after": [16, 42]},
  "settings_opened": true,
  "back_to_workbench": true,
  "pages": {"日志": true, "问题": true},
  "status": "passed"
}
```

说明：断言包含“设置页已打开 / 已返回工作台 / 日志与问题页已打开 / 15 个产物 / 进程存活”，
不再是单纯“画面有变化”。Windows 1024×768 桌面下工作台、设置、日志、问题页均完整可用；
125% / 150% 缩放的物理像素观感仍需目标机器目视确认。

随包字体在 Windows 原生 Tk 下注册成功之后，页面标题和空状态使用楷书；Linux 下同样的
子集通过 fontconfig 加载，`tests/display_font_contract.py` 在本地 20 项回归中通过。
