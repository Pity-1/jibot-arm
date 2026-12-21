@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo  Jibot 六轴机械臂 · 上位机
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有找到 python，请先安装 Python 3.8+ 并勾选 "Add to PATH"。
  pause
  exit /b 1
)

python -c "import serial" >nul 2>nul
if errorlevel 1 (
  echo [提示] 正在安装串口库 pyserial ...
  python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple pyserial
)

python jibot_controller.py
pause
