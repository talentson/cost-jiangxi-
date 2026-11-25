#requires -Version 5.1
# Move out/ cleanup candidates to out/_trash/<date>/; never delete.
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\cleanup_out.ps1 -WhatIf
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\cleanup_out.ps1
param(
    [switch]$WhatIf,
    [string]$Candidates = "out\qa\cleanup_candidates_20261125.tsv",
    [string]$Manifest = "out\qa\cleanup_manifest_20261125.tsv",
    [string]$TrashRoot = "out\_trash\20261125"
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path -LiteralPath $Candidates)) {
    Write-Output "CLEANUP=FAIL reason=candidates_missing"
    exit 2
}

$protected = @(
    'out\qa\recon',
    'out\reports',
    'out\交付',
    'out\验收',
    'out\信息价',
    'out\_trash'
)

function Test-Protected([string]$path) {
    if ($path -match '\.sqlite$') { return $true }
    foreach ($p in $protected) {
        if ($path -eq $p -or $path.StartsWith($p + '\')) { return $true }
    }
    return $false
}

$rows = Import-Csv -Path $Candidates -Delimiter "`t" -Encoding UTF8
$trash = @($rows | Where-Object { $_.decision -eq 'trash' })
$moved = @()
$skipped = @()

foreach ($row in $trash) {
    $src = $row.path
    if (Test-Protected $src) { $skipped += $src; continue }
    if (-not (Test-Path -LiteralPath $src)) { $skipped += $src; continue }
    $rel = $src -replace '^out\\', ''
    $dest = Join-Path $TrashRoot $rel
    if ($WhatIf) {
        Write-Output ("WOULD_MOVE`t{0}`t{1}" -f $src, $dest)
        continue
    }
    $parent = Split-Path -Parent $dest
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    Move-Item -LiteralPath $src -Destination $dest -Force
    $moved += [pscustomobject]@{
        source = $src
        dest = $dest
        kind = $row.kind
        size_bytes = $row.size_bytes
        files = $row.files
        moved_at = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    }
}

if ($WhatIf) {
    Write-Output ("CLEANUP=DRYRUN trash={0} skipped={1}" -f $trash.Count, $skipped.Count)
    exit 0
}

$moved | Export-Csv -Path $Manifest -NoTypeInformation -Encoding UTF8 -Delimiter "`t"
Write-Output ("CLEANUP=PASS moved={0} skipped={1} manifest={2}" -f $moved.Count, $skipped.Count, $Manifest)
exit 0
