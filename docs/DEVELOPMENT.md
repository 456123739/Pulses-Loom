# 开发与验证指南

## 1. 目录

```
Pulses Loom/
├── ntlg_lootgen.py          # v6 主程序（迁移期保留）
├── NTLG-v6.spec             # 旧版 PyInstaller 配置
├── tests/                   # 现有回归 + 新基线
├── docs/                    # 审计/架构/计划
├── audit/                   # 审计产物（截图、基线 JSON）
├── build/ dist/ .venv/      # 生成物，不纳入 Git
└── src/ frontend/           # 后续新增（Phase 1+）
```

## 2. 环境

要求：

- Python 3.11（现有测试在 3.11.2 通过）
- Tk 8.6（GUI 测试）
- Linux 下 GUI 测试需要 Xvfb / X11 DISPLAY
- Windows 打包需要 PyInstaller 6.22.3

重建虚拟环境（迁移后旧 `.venv` 的 pip shebang 指向旧路径）：

```bash
python3 -m venv --clear .venv
.venv/bin/python -m pip install --upgrade pip
# 只有需要打包时：
.venv/bin/python -m pip install pyinstaller==6.22.3
```

Windows：

```bat
py -3 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install pyinstaller==6.22.3
```

## 3. 运行旧版 GUI

```bash
.venv/bin/python ntlg_lootgen.py
```

程序按运行目录查找 `saves/` 与 `tacz/`。开发时可在临时目录创建 fixture：

```bash
.venv/bin/python tests/make_fixture.py
# fixture 在 tests/fixture/tacz
```

## 4. 运行 CLI

```bash
.venv/bin/python ntlg_lootgen.py --headless \
  --source tests/fixture/tacz \
  --save Summit --datapack nrg_maincontrol \
  --saves-root /tmp/tlg-out \
  --blacklist tests/fixture/tacz/blacklist.txt \
  --report /tmp/tlg-report.json \
  --quiet
```

## 5. 测试

### 5.1 现有测试

```bash
.venv/bin/python tests/make_fixture.py
.venv/bin/python tests/run_regression.py
.venv/bin/python tests/dup_repro.py
```

GUI（需要 Xvfb）：

```bash
Xvfb :99 -screen 0 1280x800x24 &
DISPLAY=:99 .venv/bin/python tests/verify_all.py
DISPLAY=:99 .venv/bin/python tests/e2e_dup_gui.py
```

### 5.2 行为基线

```bash
.venv/bin/python tests/baseline/check_baseline.py
```

输出 `PASS: 15 outputs match the v1.0.0 semantic baseline` 即通过。

重新生成基线（只在**有意**改变游戏输出时）：

```bash
.venv/bin/python tests/baseline/capture_baseline.py
git diff -- audit/baseline/v1.0.0_cli_fixture.json
```

重新生成后必须在 PR/变更记录中说明：哪个输出变了、为什么、对游戏掉落的影响。

### 5.3 一键验证（Phase 0 起）

```bash
python3 tests/run_all.py
```

该脚本会：

1. `py_compile`；
2. 生成 fixture；
3. 跑 v5/v6 回归、重复检测、基线；
4. 如果有 `DISPLAY`，跑 GUI 验证；否则标记 SKIP；
5. 输出 PASS/FAIL 汇总。

## 6. 审计快照

```bash
python3 scripts/audit_snapshot.py
```

生成/更新 `audit/metrics.json`。它只读源码和 Git 状态，不修改业务文件。

## 7. 构建旧版 exe

Linux：

```bash
./build_exe.sh
```

Windows：

```bat
build_exe.bat
```

注意：新构建使用 `Pulses-Loom.spec`，`build_exe.bat`/`build_exe.sh` 与 CI 已统一调用 spec；`NTLG-v6.spec` 仅保留用于旧版对照。

## 8. Git 约定

- 主分支：`main`（v6 基线）
- 升级分支：`upgrade/v7`
- 不把 `.venv/`、`build/`、`dist/`、测试临时目录提交到 Git
- 每个 Phase 一个 tag：`v7.0.0-alpha.1`、`v7.0.0-beta.1`、`v7.0.0`
- 行为变更与纯重构分开提交
- 不 push 到旧远端，除非明确配置新仓库

## 9. 代码风格（Phase 1 起）

- Python：Ruff（line length 100，target py311）
- 类型：领域层尽量 `dataclass(frozen=True)`；公共 API 加类型
- 异常：不要 `except Exception: pass`；捕获具体异常并记录 `Issue`
- 路径：统一走 `PathGuard`
- 删除：统一走 `TrashPort`，禁止永久删除 fallback
- 输出：统一走 `OutputWriter`，禁止直接 `open(..., 'w')` 写正式目录
- 前端：TypeScript strict；组件不直接 fetch，统一 `lib/api`
- 图标：Phosphor，不用 emoji

## 10. 常见问题

**Q：迁移后 `pip` 报 `bad interpreter`？**
A：旧 `.venv` 的 shebang 指向 `/home/admin/NS/ntlg-tacz-lootgen/.venv/bin/python3`。重建虚拟环境即可。

**Q：GUI 测试报 `no display name`？**
A：启动 Xvfb 并设置 `DISPLAY=:99`。

**Q：基线失败但输出“看起来一样”？**
A：检查 `tests/baseline/check_baseline.py` 的差异输出；常见原因是条目顺序/字段/rolls 变了，或夹具被改。

**Q：能直接改 `ntlg_lootgen.py` 吗？**
A：Phase 1 起优先在 `src/tlg` 实现并让旧入口调用；纯修复可以改旧文件，但必须加测试并跑基线。
