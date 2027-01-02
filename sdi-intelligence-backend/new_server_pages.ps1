<#
New server, step 2 (2 Jan 2027, SCRUM-431): installs SDI Intelligence's Sage X3 pages on VM 1 and tests every one.
Nobody is moved: people stay on the old server until the front door there is pointed here (step 3).

Run ON VM 1 (10.0.0.249), in PowerShell as administrator, after new_server_setup.ps1:
    powershell -ExecutionPolicy Bypass -File \\10.0.0.5\c$\SDI_X3\repo\sdi-intelligence-backend\new_server_pages.ps1

  1. brings the latest repo and the saved reports (SDI_X3_runs) from the old server
  2. puts x3_pages_app.py, x3_pages_split.py and session_from_portal.py beside the portal's own files
  3. installs the service SDISagePages on port 8071, and six readers (SDISageReader1 to 6, ports 8072 to 8077) that share
     the looking-up between this machine's processors (why: x3_pages_split.py). The overnight read and the real-time cache
     are OFF until step 3, so nothing runs on both servers
  4. lets only the old server (the front door) reach those ports
  5. opens every page here and on the old server, and compares them (new_server_check.py pages),
     reads one product from each Sage X3 environment (sage), then times both servers with 1 and 15 people (speed)
Undo:  ... new_server_pages.ps1 -Undo     (removes the services and the firewall rule; the copied files stay)
#>
param([string]$From = "10.0.0.5", [string]$OldRoot = "", [string]$Root = "C:", [string]$For = "SDI-AIBVM01", [int]$Port = 8071, [int]$Readers = 6, [int]$Secs = 15, [switch]$Undo)
$ErrorActionPreference = "Continue"
if (-not $OldRoot) { $OldRoot = "\\$From\c`$" }
$Backend = "$Root\ClaudeVision\sdi-intelligence-backend"
$Repo    = "$Root\SDI_X3\repo"
$Py      = "$Backend\.venv\Scripts\python.exe"
$Nssm    = "$Root\Tools\nssm.exe"
$Svc     = "SDISagePages"
$Services = @($Svc) + @(1..12 | ForEach-Object { "SDISageReader$_" })
$Rule    = "SDI Intelligence Sage X3 pages (from the front door)"
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { $lines.Add($t); Write-Host $t }
function Finish { ($lines -join "`r`n") | Set-Clipboard; Write-Host ""; Write-Host "The result is on your clipboard: paste it to Claude." -ForegroundColor Yellow }
function Stop-Here([string]$t) { Say "STOPPED: $t"; Finish; exit 1 }

Say "== New server, step 2: $env:COMPUTERNAME, $(Get-Date -Format 'dd MMM yyyy HH:mm') =="
if ($env:COMPUTERNAME -ne $For) { Stop-Here "this is $env:COMPUTERNAME, not $For. Run it on VM 1 (10.0.0.249). Nothing was changed" }
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Stop-Here "open PowerShell as administrator and run it again. Nothing was changed" }
if ($Undo) {
    foreach ($s in $Services) { if (Get-Service $s -ErrorAction SilentlyContinue) { & $Nssm stop $s 2>&1 | Out-Null; & $Nssm remove $s confirm 2>&1 | Out-Null } }
    Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Say "  OK    the services and their firewall rule are removed"; Finish; exit 0
}
foreach ($f in $Py, $Nssm, "$Backend\.env") { if (-not (Test-Path -LiteralPath $f)) { Stop-Here "$f isn't here: run new_server_setup.ps1 first" } }
if (Test-Path "$Root\ProgramData\SDI\new_server_live.txt") { Stop-Here "people are already using this server, so it mustn't be overwritten. Nothing was changed" }
foreach ($s in $Services) { if (Get-Service $s -ErrorAction SilentlyContinue) { & $Nssm stop $s 2>&1 | Out-Null } }
Start-Sleep 2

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
foreach ($f in "x3_pages_app.py", "x3_pages_split.py", "session_from_portal.py") {
    if (-not (Test-Path "$Repo\sdi-intelligence-backend\$f")) { Stop-Here "$f isn't in the repo on the old server: pull and robocopy on your laptop first, then run this again" }
    Copy-Item "$Repo\sdi-intelligence-backend\$f" $Backend -Force
}

Say ""; Say "== 2 The services =="
function Add-Pages([string]$Name, [int]$On, [string]$Title, [string[]]$Extra) {
    $busy = Get-NetTCPConnection -LocalPort $On -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($busy) { Stop-Here "port $On is already in use here (process $($busy.OwningProcess))" }
    if (-not (Get-Service $Name -ErrorAction SilentlyContinue)) { & $Nssm install $Name $Py 2>&1 | Out-Null }
    $log = "$Backend\x3_pages$(if ($On -ne $Port) { "_$On" }).log"
    $vars = @("SDI_SESSION_FROM=http://${From}:8071", "LIVE_ORDERS_OVERNIGHT=off", "X3_LIVE=0", "PYTHONIOENCODING=utf-8") + $Extra
    & $Nssm set $Name Application $Py 2>&1 | Out-Null
    & $Nssm set $Name AppParameters "-m uvicorn x3_pages_app:app --host 0.0.0.0 --port $On --proxy-headers --forwarded-allow-ips $From" 2>&1 | Out-Null
    & $Nssm set $Name AppDirectory $Backend 2>&1 | Out-Null
    & $Nssm set $Name AppEnvironmentExtra $vars 2>&1 | Out-Null
    & $Nssm set $Name AppStdout $log 2>&1 | Out-Null
    & $Nssm set $Name AppStderr $log 2>&1 | Out-Null
    & $Nssm set $Name DisplayName $Title 2>&1 | Out-Null
    & $Nssm set $Name Start SERVICE_AUTO_START 2>&1 | Out-Null
    & $Nssm start $Name 2>&1 | Out-Null
}
$last = $Port + $Readers
Add-Pages $Svc $Port "SDI Intelligence Sage X3 pages" @()
for ($n = 1; $n -le $Readers; $n++) { Add-Pages "SDISageReader$n" ($Port + $n) "SDI Intelligence Sage X3 pages, reader $n" @("SDI_PAGES_ROLE=reader", "X3_LIVE_WORKER=0") }
Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Action Allow -Protocol TCP -LocalPort "$Port-$last" -RemoteAddress $From | Out-Null
$good = 0
foreach ($on in $Port..$last) {
    $up = $null
    for ($i = 0; $i -lt 60 -and -not $up; $i++) { try { $up = Invoke-RestMethod "http://127.0.0.1:$on/api/x3-pages/health" -TimeoutSec 3 } catch { Start-Sleep 1 } }
    $want = if ($on -eq $Port) { "main" } else { "reader" }
    if ($up -and $up.role -eq $want) { $good++; $seen = $up; continue }
    Say "  FAIL  port $on $(if ($up) { "answered as '$($up.role)', not '$want'" } else { "didn't answer within a minute" }). The end of its log:"
    Get-Content "$Backend\x3_pages$(if ($on -ne $Port) { "_$on" }).log" -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { Say "        $_" }
}
if ($good -ne $Readers + 1) { Finish; exit 1 }
Say "  OK    running on $($seen.server): the main one on port $Port and $Readers readers up to port $last (only $From can reach them)"
Say "        overnight read: $($seen.overnight), real-time cache: $(if ($seen.real_time -eq '1') { 'on' } else { 'off' })"

$with = @("--backend", $Backend, "--new-url", "http://127.0.0.1:$Port", "--old-url", "http://${From}:8071")
if ($Readers) { $with += @("--readers", "$($Port + 1)-$last") }
& $Py "$Repo\sdi-intelligence-backend\new_server_check.py" pages @with 2>&1 | ForEach-Object { Say "$_" }
& $Py "$Repo\sdi-intelligence-backend\new_server_check.py" sage --backend $Backend --old-root $OldRoot 2>&1 | ForEach-Object { Say "$_" }
& $Py "$Repo\sdi-intelligence-backend\new_server_check.py" speed @with --secs $Secs 2>&1 | ForEach-Object { Say "$_" }
Say ""; Say "Nobody has been moved: everyone is still on the old server."
Finish
