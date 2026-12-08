# x3_sync.ps1 - the Sage X3 top-up, one round for each environment (8 Dec).
#
# James: "Dave's / SDI Intelligence need to read from sagex3 not from files". Run by Task Scheduler every 5 minutes:
# for each data set the screens use, ask Sage X3 (read-only, the portal's API connection) only for what changed since
# the last round, and swap those rows into the copy the screens read. A round with nothing changed is about a dozen
# 0.2-second questions. The 05:30 full read and Live Orders' Regenerate carry on as before (they also catch records
# deleted in Sage X3, which have no change time to find). Nothing is written to Sage X3.
#
# Run once by hand first (server window):
#   powershell -NoProfile -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sagex3\integration\x3_api\x3_sync.ps1
# Each round's line is in <exports folder>\sync.log; where each data set got to is in sync_state.json beside it.
param(
    [string]$Python = "C:\Program Files\Python310\python.exe",
    [string]$Config = "C:\ProgramData\SDI\x3_api.json",                # the portal's read-only connection (X3_API_CONFIG)
    [string]$Exports = "C:\ProgramData\SDI\LiveOrders\X3_exports",     # the portal's exports (X3_EXPORT_DIR; _UAT beside it)
    [string[]]$Envs = @("uat", "mig")
)
$env:X3_API_CONFIG = $Config
$env:X3_EXPORT_DIR = $Exports
$env:PYTHONIOENCODING = "utf-8"
$script = Join-Path $PSScriptRoot "x3_api.py"
$code = 0
foreach ($e in $Envs) {
    & $Python $script sync --env $e
    if ($LASTEXITCODE -ne 0) { $code = $LASTEXITCODE }
}
exit $code
