@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 936 >nul
title 江西计价引擎 - Web 编制台
set "HERE=%~dp0"
if not "%HERE:~3%"=="" set "HERE=%HERE:~0,-1%"
cd /d "%HERE%" >nul 2>nul
if errorlevel 1 exit /b 3
set "JXJIA_WS=%HERE%"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONIOENCODING=gbk:replace"
set "TEMP=%HERE%\_tmp"
set "TMP=%TEMP%"
if not exist "%TEMP%" mkdir "%TEMP%" >nul 2>nul

if not defined JXJIA_PY if exist "%HERE%\.venv\Scripts\python.exe" set "JXJIA_PY=%HERE%\.venv\Scripts\python.exe"
if not defined JXJIA_PY for /f "delims=" %%P in ('where python.exe 2^>nul') do if not defined JXJIA_PY set "JXJIA_PY=%%P"
if not defined JXJIA_PY exit /b 3
if not exist "%JXJIA_PY%" exit /b 3
echo LAUNCHER_PYTHON="%JXJIA_PY%"

set "CHECK_ONLY="
if /i "%~1"=="--check" set "CHECK_ONLY=1"
set "PORT=8765"
if not defined CHECK_ONLY if not "%~1"=="" set "PORT=%~1"

"%JXJIA_PY%" -B -c "import fastapi, uvicorn, openpyxl, xlrd, tools.web.v1_workbench, tools.model.project"
if errorlevel 1 (
    echo LAUNCHER_PRECHECK=FAIL
    echo 依赖或模块导入失败。请安装 fastapi uvicorn openpyxl xlrd，或修正 JXJIA_PY。
    exit /b 4
)
echo LAUNCHER_PRECHECK=PASS
if defined CHECK_ONLY (
    echo LAUNCHER_MODE=check
    exit /b 0
)
echo LAUNCHER_MODE=normal

call taskkill /F /IM soffice.bin >nul 2>nul
start "" cmd /d /c powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:%PORT%/'"
"%JXJIA_PY%" -B -m uvicorn tools.web.app:app --host 127.0.0.1 --port %PORT% --log-level warning
set "SERVER_RC=%ERRORLEVEL%"

echo.
echo 服务已停止。
exit /b %SERVER_RC%
