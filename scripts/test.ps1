#requires -Version 5.1
# One-command test gate for D:\dsh\计价软件.
# ASCII-only on purpose: PowerShell 5.1 may decode BOM-less UTF-8 as GBK.
param(
    [ValidateSet('fast', 'core', 'full')]
    [string]$Tier = 'full'
)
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
Write-Output ('TIER=' + $Tier)

# fast is a curated core set: pricing/fee/caliber only, target < 60s.
$fastTests = @(
    'tests/test_pricing.py',
    'tests/test_fee_program.py',
    'tests/test_fee_rate_2004.py',
    'tests/test_2013_2004_identity.py',
    'tests/test_amount_guard.py',
    'tests/test_bill_rules.py',
    'tests/test_export_caliber_labeling.py',
    'tests/test_caliber_pair_scan.py'
)

if ($Tier -eq 'fast') {
    $pytestArgs = @('-m', 'pytest') + $fastTests + @(('--basetemp=' + $base))
} else {
    $pytestArgs = @('-m', 'pytest', 'tests', ('--basetemp=' + $base))
}
if ($Tier -eq 'core') {
    $pytestArgs += @('-m', 'not integration')
}

$sw = [System.Diagnostics.Stopwatch]::StartNew()
& $python @pytestArgs
$code = $LASTEXITCODE
$sw.Stop()
Write-Output ('SECONDS=' + [int]$sw.Elapsed.TotalSeconds)
if ($code -eq 0) {
    Write-Output 'TESTS=PASS'
} else {
    Write-Output ('TESTS=FAIL exit=' + $code)
}
exit $code