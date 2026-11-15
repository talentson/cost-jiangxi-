@echo off
chcp 936 >nul
title 江西计价引擎 - Web 最小界面（只读）
set PYTHONUTF8=1
set TEMP=D:\dsh\计价软件\_tmp
set TMP=%TEMP%
set PY=D:\工作\audit\.venv\Scripts\python.exe
set APPDIR=D:\dsh\计价软件\tools\web
set PORT=8765
if not "%~1"=="" set PORT=%~1

taskkill /F /IM soffice.bin >nul 2>nul
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:%PORT%/'"

"%PY%" -m uvicorn app:app --app-dir "%APPDIR%" --host 127.0.0.1 --port %PORT% --log-level warning

echo.
echo 服务已停止。按任意键关闭。
pause >nul
