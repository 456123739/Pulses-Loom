#!/usr/bin/env bash
# Linux/macOS 单文件构建（Windows 请双击 build_exe.bat）
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
.venv/bin/pip install --quiet --upgrade pyinstaller
.venv/bin/pyinstaller --noconfirm --clean NTLG_LootGen.spec
echo "完成: dist/NTLG_LootGen"
