#requires -Version 5.1
# One-command test gate for D:\dsh\计价软件.
# ASCII-only on purpose: PowerShell 5.1 may decode BOM-less UTF-8 as GBK.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Output 'TESTS=FAIL reason=venv_missing'
    exit 2
}

$env:PYTHONUTF8 = '1'
$env:TEMP = Join-Path $root '_tmp'
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null

$base = Join-Path $root ('out\qa\pytest_full_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Force -Path $base | Out-Null

Write-Output ('PYTHON=' + (& $python -V 2>&1))
& $python -c 'import pytest' 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Output 'TESTS=FAIL reason=pytest_missing'
    exit 3
}
Write-Output ('BASETEMP=' + $base)

& $python -m pytest tests --basetemp=$base
$code = $LASTEXITCODE
if ($code -eq 0) {
    Write-Output 'TESTS=PASS'
} else {
    Write-Output ('TESTS=FAIL exit=' + $code)
}
exit $code