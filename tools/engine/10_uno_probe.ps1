# P0-1 LibreOffice 26.2 UNO roundtrip: read ODS template -> fill -> export XLSX/PDF
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File tools\engine\10_uno_probe.ps1 -Port 2072
#
# Measured facts (2026-11-07, LibreOffice 26.2.1.2 buildid 620):
#  * soffice must be started from PowerShell/Start-Process, NOT from python Popen (launcher exits -1)
#  * UNO client must be LibreOffice's bundled python; the venv's uno breaks the bridge on first call
#  * creating a "private:factory/scalc" doc over UNO crashes the office -> template is built from
#    openpyxl xlsx -> soffice --convert-to ods, then only loaded (never created) over UNO
#  * port check uses netstat: Get-NetTCPConnection is blocked by the session sandbox
param([int]$Port = 2072)

$ErrorActionPreference = 'Continue'
$base = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent      # D:\dsh\计价软件
$exe = 'C:\Program Files\LibreOffice\program\soffice.exe'
$loPy = 'C:\Program Files\LibreOffice\program\python.exe'
$venvPy = 'D:\工作\audit\.venv\Scripts\python.exe'
$prof = Join-Path $base '_lo_profile_engine'
$outdir = Join-Path $base 'out\engine\lo'
$pidfile = Join-Path $outdir 'soffice.pid'
$tplXlsx = Join-Path $outdir '单位工程费汇总_模板.xlsx'
$tplOds = Join-Path $outdir '单位工程费汇总_模板.ods'
New-Item -ItemType Directory -Force -Path $outdir | Out-Null

function Test-Port([int]$p) {
    $lines = netstat -ano | Select-String -Pattern (":" + $p + "\s+.*LISTENING")
    return [bool]$lines
}

Write-Output "[1/7] cleanup last run (only via pidfile; the user's own LibreOffice is untouched)"
if (Test-Path $pidfile) {
    $old = (Get-Content $pidfile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($old -match '^\d+$') {
        Stop-Process -Id ([int]$old) -Force -ErrorAction SilentlyContinue
        Write-Output "  killed stale soffice.bin pid=$old"
    }
    Remove-Item $pidfile -Force -ErrorAction SilentlyContinue
}
if (Test-Port $Port) { Write-Output "  !! port $Port already in use, pass another -Port"; exit 2 }

if (-not (Test-Path $tplOds)) {
    Write-Output "[2/7] build template: openpyxl xlsx -> soffice --convert-to ods"
    & $venvPy (Join-Path $base 'tools\engine\12_make_template_xlsx.py')
    if ($LASTEXITCODE -ne 0) { Write-Output "  !! template xlsx failed"; exit 4 }
    $convProf = Join-Path $env:TEMP 'lo_conv_engine'
    $convUri = (New-Object System.Uri($convProf)).AbsoluteUri
    $sw0 = [Diagnostics.Stopwatch]::StartNew()
    $cp = Start-Process -FilePath $exe -ArgumentList @(
        '--headless', '--norestore', '--convert-to', 'ods', '--outdir', $outdir,
        "-env:UserInstallation=$convUri", $tplXlsx) -PassThru
    $null = $cp.WaitForExit(180000)
    $sw0.Stop()
    if (-not (Test-Path $tplOds)) { Write-Output ("  !! ods conversion failed after {0:N1}s" -f $sw0.Elapsed.TotalSeconds); exit 4 }
    Write-Output ("  template {0} bytes in {1:N1}s" -f (Get-Item $tplOds).Length, $sw0.Elapsed.TotalSeconds)
} else {
    Write-Output "[2/7] template ODS already present: $tplOds"
}

Write-Output "[3/7] start soffice (--headless + socket acceptor, isolated user profile)"
New-Item -ItemType Directory -Force -Path $prof | Out-Null
$uri = (New-Object System.Uri($prof)).AbsoluteUri
$loArgs = @(
    '--headless', '--invisible', '--norestore', '--nologo',
    "--pidfile=$pidfile",
    "--accept=socket,host=127.0.0.1,port=$Port;urp;StarOffice.ComponentContext",
    "-env:UserInstallation=$uri"
)
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $exe -ArgumentList $loArgs -PassThru
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Milliseconds 1000
    if (Test-Port $Port) { $ok = $true; break }
}
$sw.Stop()
if (-not $ok) { Write-Output ("  !! soffice not listening on $Port after {0:N0}s" -f $sw.Elapsed.TotalSeconds); exit 3 }
$binpid = (Get-Content $pidfile -ErrorAction SilentlyContinue | Select-Object -First 1)
Write-Output ("  listening in {0:N1}s, launcher pid={1}, soffice.bin pid={2}" -f $sw.Elapsed.TotalSeconds, $p.Id, $binpid)

Write-Output "[4/7] UNO client: load ODS template -> fill -> export XLSX/PDF (bundled python)"
$env:PYTHONUTF8 = '1'
$env:UNO_PORT = "$Port"
$env:BASE_DIR = $base
& $loPy (Join-Path $base 'tools\engine\lo_uno.py')
$rc1 = $LASTEXITCODE

Write-Output "[5/7] terminate soffice"
if (Test-Path $pidfile) {
    $binpid = (Get-Content $pidfile | Select-Object -First 1)
    if ($binpid -match '^\d+$') { Stop-Process -Id ([int]$binpid) -Force -ErrorAction SilentlyContinue }
}
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue

Write-Output "[6/7] independent readback with openpyxl"
& $venvPy (Join-Path $base 'tools\engine\11_verify_xlsx.py')
$rc2 = $LASTEXITCODE

Write-Output "[7/7] done"
if ($rc1 -eq 0 -and $rc2 -eq 0) {
    Write-Output "P0-1 RESULT: PASS"
    exit 0
} else {
    Write-Output "P0-1 RESULT: FAIL (client=$rc1 verify=$rc2)"
    exit 1
}
