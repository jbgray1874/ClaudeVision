<#
New server, step 2 (2 Jan 2027, SCRUM-431): installs SDI Intelligence's Sage X3 pages on VM 1 and tests every one.
Nobody is moved: people stay on the old server until the front door there is pointed here (step 3).

Run ON VM 1 (10.0.0.249), in PowerShell as administrator, after new_server_setup.ps1:
    powershell -ExecutionPolicy Bypass -File \\10.0.0.5\c$\SDI_X3\repo\sdi-intelligence-backend\new_server_pages.ps1

  1. brings the latest repo and the saved reports (SDI_X3_runs) from the old server
  2. puts x3_pages_app.py and session_from_portal.py beside the portal's own files
  3. installs the service SDISagePages on port 8071. Its overnight read and real-time cache are OFF until step 3, so
     nothing runs on both servers
  4. lets only the old server (the front door) reach port 8071
  5. opens every page here and on the old server, and compares them (new_server_check.py pages),
     then reads one product from each Sage X3 environment (new_server_check.py sage)
Undo:  ... new_server_pages.ps1 -Undo     (removes the service and the firewall rule; the copied files stay)
#>
param([string]$From = "10.0.0.5", [string]$OldRoot = "", [string]$Root = "C:", [string]$For = "SDI-AIBVM01", [int]$Port = 8071, [switch]$Undo)
$ErrorActionPreference = "Continue"
if (-not $OldRoot) { $OldRoot = "\\$From\c`$" }
$Backend = "$Root\ClaudeVision\sdi-intelligence-backend"
$Repo    = "$Root\SDI_X3\repo"
$Py      = "$Backend\.venv\Scripts\python.exe"
$Nssm    = "$Root\Tools\nssm.exe"
$Svc     = "SDISagePages"
$Rule    = "SDI Intelligence Sage X3 pages (from the front door)"
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { $lines.Add($t); Write-Host $t }
function Finish { ($lines -join "`r`n") | Set-Clipboard; Write-Host ""; Write-Host "The result is on your clipboard: paste it to Claude." -ForegroundColor Yellow }
function Stop-Here([string]$t) { Say "STOPPED: $t"; Finish; exit 1 }

Say "== New server, step 2: $env:COMPUTERNAME, $(Get-Date -Format 'dd MMM yyyy HH:mm') =="
if ($env:COMPUTERNAME -ne $For) { Stop-Here "this is $env:COMPUTERNAME, not $For. Run it on VM 1 (10.0.0.249). Nothing was changed" }
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Stop-Here "open PowerShell as administrator and run it again. Nothing was changed" }
if ($Undo) {
    if (Get-Service $Svc -ErrorAction SilentlyContinue) { & $Nssm stop $Svc 2>&1 | Out-Null; & $Nssm remove $Svc confirm 2>&1 | Out-Null }
    Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Say "  OK    the service and its firewall rule are removed"; Finish; exit 0
}
foreach ($f in $Py, $Nssm, "$Backend\.env") { if (-not (Test-Path -LiteralPath $f)) { Stop-Here "$f isn't here: run new_server_setup.ps1 first" } }
if (Test-Path "$Root\ProgramData\SDI\new_server_live.txt") { Stop-Here "people are already using this server, so it mustn't be overwritten. Nothing was changed" }
if (Get-Service $Svc -ErrorAction SilentlyContinue) { & $Nssm stop $Svc 2>&1 | Out-Null; Start-Sleep 2 }

Say ""; Say "== 1 The latest files =="
foreach ($rel in @("SDI_X3\repo", "Users\administrator.SDI\SDI_X3_runs")) {
    $src = "$OldRoot\$rel"; $dst = "$Root\$rel"
    if (-not (Test-Path -LiteralPath $src)) { Say "  CHECK $rel : not on the old server"; continue }
    if ($rel -match "SDI_X3_runs") {
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        & icacls $dst /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Here "couldn't lock $dst, so nothing was copied into it" }
    }
    $log = Join-Path $env:TEMP ("sdi_step2_" + ($rel -replace "[\\ :.]", "_") + ".log")
    & robocopy $src $dst /E /COPY:DAT /DCOPY:T /R:1 /W:1 /MT:16 /XJ /NP /NDL "/LOG:$log" | Out-Null
    $code = $LASTEXITCODE
    Say "  $(if ($code -lt 8) { 'OK   ' } else { 'CHECK' }) $rel : $(@(Get-ChildItem -LiteralPath $dst -Recurse -File -Force -ErrorAction SilentlyContinue).Count) files$(if ($code -ge 8) { " (robocopy $code, see $log)" })"
}
foreach ($f in "x3_pages_app.py", "session_from_portal.py") {
    if (-not (Test-Path "$Repo\sdi-intelligence-backend\$f")) { Stop-Here "$f isn't in the repo on the old server: pull and robocopy on your laptop first, then run this again" }
    Copy-Item "$Repo\sdi-intelligence-backend\$f" $Backend -Force
}

Say ""; Say "== 2 The service =="
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busy) { Stop-Here "port $Port is already in use here (process $($busy.OwningProcess))" }
if (-not (Get-Service $Svc -ErrorAction SilentlyContinue)) { & $Nssm install $Svc $Py 2>&1 | Out-Null }
& $Nssm set $Svc Application $Py 2>&1 | Out-Null
& $Nssm set $Svc AppParameters "-m uvicorn x3_pages_app:app --host 0.0.0.0 --port $Port --proxy-headers --forwarded-allow-ips $From" 2>&1 | Out-Null
& $Nssm set $Svc AppDirectory $Backend 2>&1 | Out-Null
& $Nssm set $Svc AppEnvironmentExtra "SDI_SESSION_FROM=http://${From}:8071" "LIVE_ORDERS_OVERNIGHT=off" "X3_LIVE=0" "PYTHONIOENCODING=utf-8" 2>&1 | Out-Null
& $Nssm set $Svc AppStdout "$Backend\x3_pages.log" 2>&1 | Out-Null
& $Nssm set $Svc AppStderr "$Backend\x3_pages.log" 2>&1 | Out-Null
& $Nssm set $Svc DisplayName "SDI Intelligence Sage X3 pages" 2>&1 | Out-Null
& $Nssm set $Svc Start SERVICE_AUTO_START 2>&1 | Out-Null
Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -RemoteAddress $From | Out-Null
& $Nssm start $Svc 2>&1 | Out-Null
$up = $null
for ($i = 0; $i -lt 60 -and -not $up; $i++) { Start-Sleep 1; try { $up = Invoke-RestMethod "http://127.0.0.1:$Port/api/x3-pages/health" -TimeoutSec 3 } catch {} }
if (-not $up) {
    Say "  FAIL  the service didn't answer within a minute. The end of its log:"
    Get-Content "$Backend\x3_pages.log" -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { Say "        $_" }
    Finish; exit 1
}
Say "  OK    running on $($up.server), port $Port (only $From can reach it); overnight read: $($up.overnight), real-time cache: $(if ($up.real_time -eq '1') { 'on' } else { 'off' })"

& $Py "$Repo\sdi-intelligence-backend\new_server_check.py" pages --backend $Backend --new-url "http://127.0.0.1:$Port" --old-url "http://${From}:8071" 2>&1 | ForEach-Object { Say "$_" }
& $Py "$Repo\sdi-intelligence-backend\new_server_check.py" sage --backend $Backend --old-root $OldRoot 2>&1 | ForEach-Object { Say "$_" }
Say ""; Say "Nobody has been moved: everyone is still on the old server."
Finish
