@echo off
chcp 65001 >nul
title 构建 NTLG-v6.exe（绿色单文件）
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo 未找到 Python，请先安装 Python 3.8+。
  pause & exit /b 1
)

echo [1/3] 安装/更新 PyInstaller...
%PY% -m pip install --upgrade pyinstaller || (echo 安装失败，请检查网络 & pause & exit /b 1)

echo [2/3] 构建单文件 exe...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name NTLG-v6 ^
  --add-data "ntlg_lootgen.py;." ^
  ntlg_lootgen.py || (echo 构建失败 & pause & exit /b 1)

echo [3/3] 复制到当前目录...
copy /y "dist\NTLG-v6.exe" "NTLG-v6.exe" >nul

echo.
echo 完成：NTLG-v6.exe
echo 把 exe 放到整合包目录（与 saves/、tacz/ 同级）即可直接运行。
pause
