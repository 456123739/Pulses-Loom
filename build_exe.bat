@echo off
chcp 65001 >nul
title 构建 Pulses Loom（绿色单文件）
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo 未找到 Python，请先安装 Python 3.11+。
  pause & exit /b 1
)

echo [1/3] 安装/更新 PyInstaller...
%PY% -m pip install pyinstaller==6.22.3 || (echo 安装失败，请检查网络 & pause & exit /b 1)

echo [2/3] 构建 Pulses Loom 单文件 exe...
%PY% -m PyInstaller --noconfirm --clean Pulses-Loom.spec || (echo 构建失败 & pause & exit /b 1)

echo [3/3] 复制到当前目录...
copy /y "dist\Pulses-Loom.exe" "Pulses-Loom.exe" >nul

echo.
echo 完成：Pulses-Loom.exe
echo 把 exe 放到整合包目录（与 saves/、tacz/ 同级）即可直接运行。
pause
