# Windows 实机 UI 自动化证据

- 工作流：`.github/workflows/windows-ui.yml`
- Runner：GitHub Actions `windows-latest`（Windows Server, 1024×768 桌面）
- 最近成功运行：`48966490138`（v1.2.1 tag，Windows CI）
- 产物 artifact：`Pulses-Loom-windows-ui-evidence`

## 真实输入

脚本 `tests/windows/ui_automation.py` 使用 Win32 `SetCursorPos` /
`mouse_event`，不是仅调用控件 API：

1. 启动打包后的 `Pulses-Loom.exe`；
2. 通过标题找到 PyInstaller 子进程窗口；
3. 真实拖动标题栏，窗口从 `(10,10)` 移到 `(16,42)`；
4. 点击「枪包清单」并高频截图；
5. 点击「开始生成」，实际扫描 fixture 的 3 个枪包，并校验落盘 15 个 JSON（11 枪 / 7 配件 / 2 近战）；
6. 点击侧边栏「设置」，高频截图并返回工作台。

## 截图

- `audit/windows-ui-v1.2.1-idle.png`：Windows 下工作台初始状态
- `audit/windows-ui-v1.2.1-complete.png`：真实生成完成（11 / 7 / 2，100%）
- `audit/windows-ui-v1.2.1-settings.png`：设置页（主题、线程、黑名单）
- `audit/windows-ui-v1.2.1-back.png`：返回工作台
- `audit/windows-ui-v1.2.1-contact-sheet.png`：高频帧联系表
- `audit/windows-ui-v1.2.1-report.json`：屏幕、窗口、帧数、签名与 drag 结果

## 结果

`report.json` 记录：

```json
{
  "screen": [1024, 768],
  "frames": {"inventory": 10, "settings": 10, "run": 33},
  "run_unique_frames": 7,
  "outputs": 15,
  "drag": {"before": [10, 10], "after": [16, 42], "moved": true},
  "status": "passed"
}
```

说明：测试现在会断言真实产物数量（`outputs: 15`）与进程存活，而不只看画面变化。Windows 1024×768 桌面下，工作台完整可用；设置页与工作台切换通过侧边栏真实点击完成。125% / 150% DPI 的物理缩放仍需在目标机器上另行目视确认。
