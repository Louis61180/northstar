@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 未找到虚拟环境，请先双击 setup.bat
  pause
  exit /b 1
)
echo 正在启动 Northstar QQ 机器人...
echo 需要先在 .env 填好 QQ_APPID / QQ_APPSECRET。
".venv\Scripts\python.exe" -m northstar.cli bot
pause
