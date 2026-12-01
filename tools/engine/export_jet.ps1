param()
$ErrorActionPreference = "Continue"
$cfg = Get-Content -LiteralPath "D:\dsh\计价软件\tools\engine\jet_paths.txt" -Encoding UTF8
$Root   = $cfg[0].Trim()
$OutDir = $cfg[1].Trim()
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$files = @()
foreach ($pat in @("*.XXJ","*.xxj")) {
  $files += Get-ChildItem -LiteralPath $Root -Recurse -Filter $pat -File -ErrorAction SilentlyContinue
}
foreach ($pat in @("*.Dict","*.dict")) {
  $files += Get-ChildItem -LiteralPath $Root -Recurse -Filter $pat -File -ErrorAction SilentlyContinue
}
$files = $files | Sort-Object FullName -Unique
Write-Output ("FILES: " + @($files).Count)

foreach ($f in $files) {
  $rel = $f.FullName.Substring($Root.Length)
  $base = [System.IO.Path]::GetFileNameWithoutExtension($rel.Replace([char]92,"_"))
  $conn = New-Object -ComObject ADODB.Connection
  try {
    $conn.Open("Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$($f.FullName);Mode=Read")
  } catch {
    Write-Output ("FAIL_OPEN | " + $f.Name + " | " + $_.Exception.Message)
    continue
  }
  $tabs = @()
  $sch = $conn.OpenSchema(20)
  while (-not $sch.EOF) {
    if ($sch.Fields.Item("TABLE_TYPE").Value -eq "TABLE") { $tabs += [string]$sch.Fields.Item("TABLE_NAME").Value }
    $sch.MoveNext()
  }
  $sch.Close()
  foreach ($t in $tabs) {
    $safeT = $t -replace '[\\/:*?"<>|]','_'
    $out = Join-Path $OutDir ($base + "__" + $safeT + ".csv")
    try {
      $rs = $conn.Execute("SELECT * FROM [$t]")
      $cols = @()
      for ($i=0; $i -lt $rs.Fields.Count; $i++) { $cols += [string]$rs.Fields.Item($i).Name }
      $lines = New-Object System.Collections.Generic.List[string]
      $lines.Add((($cols | ForEach-Object { '"' + $_ + '"' }) -join ","))
      $n = 0
      while (-not $rs.EOF) {
        $vals = @()
        for ($i=0; $i -lt $rs.Fields.Count; $i++) {
          $v = $rs.Fields.Item($i).Value
          if ($null -eq $v) { $vals += '""' }
          else { $vals += ('"' + ($v.ToString().Replace('"','""')) + '"') }
        }
        $lines.Add(($vals -join ","))
        $n++
        $rs.MoveNext()
      }
      $rs.Close()
      [System.IO.File]::WriteAllLines($out, $lines, (New-Object System.Text.UTF8Encoding $false))
      Write-Output ("OK | " + $base + " | " + $t + " | " + $n + " rows | " + (Split-Path $out -Leaf))
    } catch {
      Write-Output ("FAIL_TAB | " + $base + " | " + $t + " | " + $_.Exception.Message)
    }
  }
  try { $conn.Close() } catch {}
}
Write-Output "DONE"
