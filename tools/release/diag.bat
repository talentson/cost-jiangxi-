@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 936 >nul
title 江西计价引擎 - 导出诊断包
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

"%JXJIA_PY%" -B -c "import tools.web.export_diag"
if errorlevel 1 (
    echo LAUNCHER_PRECHECK=FAIL
    echo 诊断模块导入失败。请检查发布包完整性或修正 JXJIA_PY。
    exit /b 4
)
echo LAUNCHER_PRECHECK=PASS
"%JXJIA_PY%" -B "%HERE%\tools\web\export_diag.py"
set "DIAG_RC=%ERRORLEVEL%"

echo.
echo 诊断包在 "%HERE%\out\diagnostics\" 下（不含定额库/工程库原件）。
exit /b %DIAG_RC%
