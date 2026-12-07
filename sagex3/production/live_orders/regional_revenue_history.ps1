# regional_revenue_history.ps1 - 2025 and 2026 from Access for Regional Revenue, in one go, no SSMS (James, 7 Dec:
# "can you not give me clean sql"). READ-ONLY towards Access: it runs regional_revenue_history.sql (SELECTs and #temp
# tables only) on ACCESS-DB01 / SDILive with your Windows login, as SSMS does from this PC; nothing in SDILive changes.
#
#   powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sagex3\production\live_orders\regional_revenue_history.ps1
#   ... -From C:\SDI_X3\regional_revenue_history.txt   (the plain way: the SSMS grid of regional_revenue_history_plain.sql,
#                                                    saved with Save Results As > Text (Tab delimited); skips step 1)
#
# 1. runs the SQL and writes the results (tab delimited, a blank line between grids, as SSMS "Results To File")
# 2. converts them with regional_revenue_history.py -> access_history.json
# 3. copies access_history.json to the server's We are SDI exports folder, where the screen reads it
# The files hold customer / supplier codes and supplier names: they stay on the PC and server, never in git.
param(
  [string]$Server = "ACCESS-DB01",
  [string]$Database = "SDILive",
  [string]$Work = "C:\SDI_X3",
  [string]$Python = "C:\Python314\python.exe",
  [string]$Dest = "\\10.0.0.5\c$\ProgramData\SDI\LiveOrders\X3_exports_UAT",
  [string[]]$Flag = @(),                     # e.g. -Flag 2025=P, only if the converter asks for it
  [string]$From = ""                         # the plain way: the grid saved from SSMS - skips step 1
)
$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"; try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}   # so £ shows as £
$here = $PSScriptRoot
$rpt = Join-Path $Work "regional_revenue_history.rpt"
$json = Join-Path $Work "access_history.json"

if ($From) {
  if (-not (Test-Path $From)) { Write-Host "No file at $From - save the SSMS grid there first (Save Results As > Text (Tab delimited))." -ForegroundColor Red; exit 1 }
  $rpt = $From; Write-Host "1/3  Using the grid saved from SSMS: $rpt"
} else {
Write-Host "1/3  Reading 2025 and 2026 from $Server / $Database (read-only) ..."
$sql = Get-Content -Raw -Encoding UTF8 (Join-Path $here "regional_revenue_history.sql")
$cn = New-Object System.Data.SqlClient.SqlConnection("Server=$Server;Database=$Database;Integrated Security=True;Application Name=SDI Regional Revenue history (read-only)")
try { $cn.Open() } catch {
  Write-Host "Couldn't connect to $Server with your Windows login: $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "Nothing was read or changed. The plain way: paste regional_revenue_history_plain.sql into SSMS, F5,"
  Write-Host "save the grid (Save Results As > Text (Tab delimited)) and run this again with -From <that file>."
  exit 1
}
$sb = New-Object System.Text.StringBuilder
$grids = 0; $rows = 0
try {
  $cmd = $cn.CreateCommand(); $cmd.CommandText = $sql; $cmd.CommandTimeout = 1800
  $r = $cmd.ExecuteReader()
  do {
    $n = 0
    while ($r.Read()) {
      $vals = for ($i = 0; $i -lt $r.FieldCount; $i++) {
        if ($r.IsDBNull($i)) { "" } else { ([string]::Format([Globalization.CultureInfo]::InvariantCulture, "{0}", $r.GetValue($i))) -replace "[`t`r`n]", " " }
      }
      [void]$sb.AppendLine(($vals -join "`t")); $n++
    }
    if ($r.FieldCount -gt 0) { [void]$sb.AppendLine(); $grids++; $rows += $n }
  } while ($r.NextResult())
  $r.Close()
} catch {
  Write-Host "The SQL stopped: $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "Nothing in SDILive was changed. Paste this message to Claude."
  exit 1
} finally { $cn.Close() }
if (-not (Test-Path $Work)) { New-Item -ItemType Directory -Path $Work | Out-Null }
[IO.File]::WriteAllText($rpt, $sb.ToString(), (New-Object System.Text.UTF8Encoding($true)))
Write-Host "     $grids grids, $rows rows -> $rpt"
}

Write-Host "2/3  Converting ..."
if (Test-Path $json) { Remove-Item $json -Force }          # never copy an older file by mistake
if (-not (Test-Path $Python)) { $Python = "python" }
$fl = @(); foreach ($f in $Flag) { $fl += @("--flag", $f) }
& $Python (Join-Path $here "regional_revenue_history.py") $rpt $json @fl
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $json)) {
  Write-Host "The converter stopped (above). Nothing was copied. Paste its message to Claude." -ForegroundColor Red
  exit 1
}

Write-Host "3/3  Copying to the server ..."
Copy-Item $json (Join-Path $Dest "access_history.json") -Force
Write-Host "     -> $(Join-Path $Dest 'access_history.json')"
Write-Host "Done. Reload Regional Revenue (We are SDI): 2026 now compares with 2025." -ForegroundColor Green
