#!/usr/bin/env bash
# Pulses Loom Linux/macOS one-file build.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
.venv/bin/python -m pip install --quiet --upgrade pyinstaller==6.22.3
.venv/bin/python -m PyInstaller --noconfirm --clean Pulses-Loom.spec
echo "完成: dist/Pulses-Loom"
