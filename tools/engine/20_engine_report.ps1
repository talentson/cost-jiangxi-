# P1: 计算引擎输出 -> UNO 报表 端到端（一条命令）
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File tools\engine\20_engine_report.ps1 [-Port 2080]
# 前置：out\engine\samples_result.json 已由 20_calc.py 生成（引擎结果）
# 链路：samples_result.json -> openpyxl 模板 -> soffice 转 ODS -> UNO 填数/写 Calc 校验公式
#       -> 导出 XLSX+PDF -> openpyxl 回读比对
param([int]$Port = 2080)

$ErrorActionPreference = 'Continue'
$base = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$exe = 'C:\Program Files\LibreOffice\program\soffice.exe'
$loPy = 'C:\Program Files\LibreOffice\program\python.exe'
$venvPy = 'D:\工作\audit\.venv\Scripts\python.exe'
$report = Join-Path $base 'out\engine\report'
$prof = Join-Path $base '_lo_profile_report'
$pidfile = Join-Path $report 'soffice.pid'
$tplXlsx = Join-Path $report '单位工程费用汇总_模板.xlsx'
$tplOds = Join-Path $report '单位工程费用汇总_模板.ods'
New-Item -ItemType Directory -Force -Path $report | Out-Null

function Test-Port([int]$p) {
    [bool](netstat -ano | Select-String -Pattern (":" + $p + "\s+.*LISTENING"))
}

Write-Output "[1/6] 前置检查：引擎结果 JSON"
$src = Join-Path $base 'out\engine\samples_result.json'
if (-not (Test-Path $src)) { Write-Output "  !! 缺 $src，先跑 20_calc.py"; exit 4 }
Write-Output ("  ok {0} bytes" -f (Get-Item $src).Length)

Write-Output "[2/6] 模板：openpyxl 生成 xlsx -> soffice --convert-to ods"
& $venvPy (Join-Path $base 'tools\engine\22_make_report_template.py')
if ($LASTEXITCODE -ne 0) { Write-Output "  !! 模板 xlsx 生成失败"; exit 4 }
$convProf = Join-Path $env:TEMP 'lo_conv_report'
$convUri = (New-Object System.Uri($convProf)).AbsoluteUri
if (Test-Path $tplOds) { Remove-Item $tplOds -Force }
$sw0 = [Diagnostics.Stopwatch]::StartNew()
$cp = Start-Process -FilePath $exe -ArgumentList @(
    '--headless', '--norestore', '--convert-to', 'ods', '--outdir', $report,
    "-env:UserInstallation=$convUri", $tplXlsx) -PassThru
$null = $cp.WaitForExit(180000)
$sw0.Stop()
if (-not (Test-Path $tplOds)) {
    Write-Output ("  !! ODS 转换失败（{0:N1}s）" -f $sw0.Elapsed.TotalSeconds); exit 4
}
Write-Output ("  模板 {0} bytes in {1:N1}s" -f (Get-Item $tplOds).Length, $sw0.Elapsed.TotalSeconds)

Write-Output "[3/6] 起 soffice（socket acceptor，独立 profile）"
if (Test-Path $pidfile) {
    $old = (Get-Content $pidfile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($old -match '^\d+$') { Stop-Process -Id ([int]$old) -Force -ErrorAction SilentlyContinue }
    Remove-Item $pidfile -Force -ErrorAction SilentlyContinue
}
if (Test-Port $Port) { Write-Output "  !! 端口 $Port 被占用，换 -Port"; exit 2 }
New-Item -ItemType Directory -Force -Path $prof | Out-Null
$uri = (New-Object System.Uri($prof)).AbsoluteUri
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $exe -ArgumentList @(
    '--headless', '--invisible', '--norestore', '--nologo', "--pidfile=$pidfile",
    "--accept=socket,host=127.0.0.1,port=$Port;urp;StarOffice.ComponentContext",
    "-env:UserInstallation=$uri") -PassThru
$ok = $false
for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Milliseconds 1000
    if (Test-Port $Port) { $ok = $true; break }
}
$sw.Stop()
if (-not $ok) { Write-Output ("  !! soffice 未监听 {0:N0}s" -f $sw.Elapsed.TotalSeconds); exit 3 }
Write-Output ("  listening in {0:N1}s" -f $sw.Elapsed.TotalSeconds)

Write-Output "[4/6] UNO 填充 + 导出（自带 python）"
$env:PYTHONUTF8 = '1'
$env:UNO_PORT = "$Port"
$env:BASE_DIR = $base
& $loPy (Join-Path $base 'tools\engine\23_fill_report.py')
$rc1 = $LASTEXITCODE

Write-Output "[5/6] 收尾 soffice"
if (Test-Path $pidfile) {
    $binpid = (Get-Content $pidfile | Select-Object -First 1)
    if ($binpid -match '^\d+$') { Stop-Process -Id ([int]$binpid) -Force -ErrorAction SilentlyContinue }
}
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue

Write-Output "[6/6] 回读校验（venv + openpyxl）"
& $venvPy (Join-Path $base 'tools\engine\24_verify_report.py')
$rc2 = $LASTEXITCODE

if ($rc1 -eq 0 -and $rc2 -eq 0) {
    Write-Output "P1 REPORT RESULT: PASS"
    exit 0
} else {
    Write-Output "P1 REPORT RESULT: FAIL (fill=$rc1 verify=$rc2)"
    exit 1
}
