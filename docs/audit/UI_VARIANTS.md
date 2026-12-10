# Pulses Loom UI 三版本对比

三套版本共用同一布局与业务逻辑，只替换 `tlg_ui/theme.py` 中的语义 token。启动时通过：

```bash
PULSES_LOOM_THEME=ink      # 默认
PULSES_LOOM_THEME=frost
PULSES_LOOM_THEME=celadon
```

## 截图

| 版本 | 截图 | 气质 |
| --- | --- | --- |
| Ink / 水墨纸 | `audit/gui-theme-ink.png` | 宣纸、炭墨、朱砂印章；安静、书卷气 |
| Frost / 霜银 | `audit/gui-theme-frost.png` | 雾蓝灰、钢蓝主操作；冷、精密、仪器感 |
| Celadon / 青瓷 | `audit/gui-theme-celadon.png` | 青瓷绿、青铜主操作；温和、低刺激 |

已实现的高级控件：

- `audit/gui-advanced-final.png`：高级设置右侧抽屉。
- `audit/gui-console-final.png`：日志/问题控制台（浅色纸面版）。
- `audit/gui-final.png`：默认 Ink 主界面。

## 评估

| 维度 | Ink | Frost | Celadon |
| --- | --- | --- | --- |
| 与“水墨”关键词贴合 | 强 | 中 | 中强 |
| 冷色调 | 中（暖纸） | 强 | 中（冷绿） |
| 长时间阅读舒适度 | 高 | 高 | 高 |
| “硬科幻”感 | 中 | 强 | 中 |
| 主按钮辨识度 | 朱砂强 | 钢蓝强 | 青铜中强 |
| 与截图/宣传物料搭配 | 高 | 高 | 中 |

**推荐**：

- 默认使用 **Ink**：最贴合用户提出的“水墨/纸感/克制”，也最不容易看腻。
- 若更强调“冷色 + 硬科幻 + 仪表盘”，选 **Frost**。
- 若希望更柔和、更东方、低刺激，选 **Celadon**。

## 立体感实现

- 卡片：3 层 2px 递减的短阴影（只在右侧/下方），表面顶部 1px 高光、底部 1px 暗边。
- 主按钮：固定 wrapper + 3 层基座，按下下移 1–2px；hover 只改底色。
- 输入/下拉：浅凹槽 + 1px 边框，不用外凸。
- 抽屉：右侧滑入，浅纸面；不再使用大面积纯黑。
- 页脚：`PULSES0 STUDIO · LOCAL ONLY · NO DATA LEAVES THIS MACHINE`。

## 已知取舍

- CustomTkinter 没有真正的模糊/透明，阴影是实色层叠；在 100% 缩放下很干净，200% 高 DPI 需要再做一次截图复核。
- 当前主题切换为“启动时选择”，尚未做运行中热切换；后续可在设置页加入重启提示或重建 UI。
- 三套主题的对比度已按正文/弱文字目标设计；仍建议在 Windows 实机做一次 ClearType 阅读检查。
