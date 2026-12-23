# x3_sync.ps1 - the Sage X3 top-up, one round for each environment (8 Dec).
#
# James: "Dave's / SDI Intelligence need to read from sagex3 not from files". Run by Task Scheduler every 5 minutes:
# for each data set the screens use, ask Sage X3 (read-only, the portal's API connection) only for what changed since
# the last round, and swap those rows into the copy the screens read. A round with nothing changed is about a dozen
# 0.2-second questions. The 05:30 full read and Live Orders' Regenerate carry on as before (they also catch records
# deleted in Sage X3, which have no change time to find). Nothing is written to Sage X3.
#
# 8 Dec, the real-time cache: the portal service now runs these rounds itself every 30 seconds (x3_live.py). While its
# heartbeat (_live_worker.json in the exports folder) is fresh, this task's rounds say "the portal's real-time worker is
# keeping this current - skipped" and change nothing; if the portal stops, they carry on as before. Keep the task.
#
# Run once by hand first (server window):
#   powershell -NoProfile -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sagex3\integration\x3_api\x3_sync.ps1
# Each round's line is in <exports folder>\sync.log; where each data set got to is in sync_state.json beside it;
# every scheduled run, with anything it printed, is in C:\ProgramData\SDI\LiveOrders\x3_sync_task.log.
param(
    [string]$Python = "C:\Program Files\Python310\python.exe",
    [string]$Config = "C:\ProgramData\SDI\x3_api.json",                # the portal's read-only connection (X3_API_CONFIG)
    [string]$Exports = "C:\ProgramData\SDI\LiveOrders\X3_exports",     # the portal's exports (X3_EXPORT_DIR; _UAT beside it)
    [string[]]$Envs = @("uat", "mig")
)
# 23 Dec: live joins in once its own settings are there (x3_api_live.json, beside the portal's)
if (-not $PSBoundParameters.ContainsKey('Envs') -and (Test-Path ($Config -replace '\.json$', '_live.json'))) { $Envs = @("live") + $Envs }
$env:X3_API_CONFIG = $Config
$env:X3_EXPORT_DIR = $Exports
$env:PYTHONIOENCODING = "utf-8"
$script = Join-Path $PSScriptRoot "x3_api.py"
# every run, with whatever it printed (errors too), in x3_sync_task.log beside the exports folders - so a scheduled run
# that fails before a round starts (settings unreadable, Python missing) still says why
$log = Join-Path (Split-Path $Exports -Parent) "x3_sync_task.log"
try { if ((Get-Item $log -ErrorAction Stop).Length -gt 1MB) { Get-Content $log -Tail 2000 | Set-Content $log -Encoding utf8 } } catch {}
"==== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') as $([Environment]::UserName)" | Out-File -Append -Encoding utf8 $log
$code = 0
foreach ($e in $Envs) {
    & $Python $script sync --env $e 2>&1 | Out-File -Append -Encoding utf8 $log
    if ($LASTEXITCODE -ne 0) { $code = $LASTEXITCODE }
    "  $e exit $LASTEXITCODE" | Out-File -Append -Encoding utf8 $log
}
exit $code
