<#
new_server_setup.ps1 - step 1 of moving SDI Intelligence's Sage X3 pages to the new server (SCRUM-431, 436, 437; 2 Jan 2027).

Run ON THE NEW MACHINE (VM 1, SDI-AIBVM01), in PowerShell as administrator:
  powershell -ExecutionPolicy Bypass -File \\10.0.0.5\c$\SDI_X3\repo\sdi-intelligence-backend\new_server_setup.ps1

What it does:
  1. copies from the old server: Python, the portal, our code and the data. The old server is only read.
  2. locks the copied settings and data to Administrators and SYSTEM
  3. installs Microsoft's SQL Server driver if the settings need one that isn't here
  4. runs new_server_check.py twice: as you (what the old server runs, which settings name it) and as SYSTEM, the account
     the portal runs as (can it open each folder, the database and Sage X3?)
It does NOT start the portal or any scheduled job here. No setting's value is shown, only its name.
It runs on VM 1 only (2 Jan: it was first run on a laptop by mistake, so it now checks the machine's name before anything).
The result is put on the clipboard. Safe to run again until the portal runs here; then it refuses, so old data can't
overwrite new.
#>
param([string]$From = "10.0.0.5", [string]$For = "SDI-AIBVM01", [switch]$NoCopy, [string]$Root = "C:", [string]$OldRoot = "")
$ErrorActionPreference = "Continue"
if (-not $OldRoot) { $OldRoot = "\\$From\c`$" }
$Backend = "$Root\ClaudeVision\sdi-intelligence-backend"
$Data    = "$Root\ProgramData\SDI"
$Repo    = "$Root\SDI_X3\repo"
$Python  = "$Root\Program Files\Python310\python.exe"
$Check   = "$Repo\sdi-intelligence-backend\new_server_check.py"
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { $lines.Add($t); Write-Host $t }
function Finish { ($lines -join "`r`n") | Set-Clipboard; Write-Host ""; Write-Host "The result is on your clipboard: paste it to Claude." -ForegroundColor Yellow }
function Stop-Here([string]$t) { Say "STOPPED: $t"; Finish; exit 1 }

Say "== New server set-up, step 1: $env:COMPUTERNAME, $(Get-Date -Format 'dd MMM yyyy HH:mm') =="
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Stop-Here "open PowerShell as administrator and run it again" }
if ($env:COMPUTERNAME -ne $For) { Stop-Here "this is $env:COMPUTERNAME, not $For. Sign in to VM 1 (10.0.0.249) by Remote Desktop and run it there. Nothing was changed" }
if ($env:COMPUTERNAME -eq "SDI-APP01" -or (Get-NetIPAddress -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq $From })) { Stop-Here "this is the old server. Run it on VM 1 (10.0.0.249). Nothing was changed" }
$svc = Get-Service SDIIntelligence -ErrorAction SilentlyContinue
if ($svc -and $svc.Status -eq "Running") { Stop-Here "the portal is already running on this machine, so copying could overwrite newer data. Nothing was changed" }
if (Test-Path "$Data\new_server_live.txt") { Stop-Here "people are already using this server, so copying would overwrite newer data. Nothing was changed" }
$pages = Get-Service SDISagePages -ErrorAction SilentlyContinue
if ($pages -and $pages.Status -eq "Running") { Stop-Here "the Sage X3 pages are running on this machine. Stop them first: Stop-Service SDISagePages. Nothing was changed" }
if (-not (Test-Path "$OldRoot\ClaudeVision")) { Stop-Here "can't open $OldRoot as $env:USERNAME. Nothing was changed" }

# ---- 1 and 2: lock the folders that hold settings and data, then copy into them
function Copy-Folder([string]$rel) {
    $src = "$OldRoot\$rel"; $dst = "$Root\$rel"
    if (-not (Test-Path -LiteralPath $src)) { Say "  --    $rel : not on the old server"; return }
    $log = Join-Path $env:TEMP ("sdi_copy_" + ($rel -replace "[\\ :.]", "_") + ".log")
    & robocopy $src $dst /E /COPY:DAT /DCOPY:T /R:1 /W:1 /MT:16 /XJ /NP /NDL "/LOG:$log" | Out-Null
    $code = $LASTEXITCODE
    $n = @(Get-ChildItem -LiteralPath $dst -Recurse -File -Force -ErrorAction SilentlyContinue).Count
    if ($code -lt 8) { Say "  OK    $rel : $n files" }
    else {
        Say "  CHECK $rel : $n files copied, but some were not (robocopy $code)"
        Select-String -LiteralPath $log -Pattern "ERROR \d+" | Select-Object -First 5 | ForEach-Object { Say ("          " + $_.Line.Trim()) }
    }
}
if (-not $NoCopy) {
    Say ""; Say "== Copying from the old server (a few minutes) =="
    foreach ($d in @("$Root\ClaudeVision", $Data)) {
        New-Item -ItemType Directory -Force -Path $d | Out-Null
        & icacls $d /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Here "couldn't lock $d, so nothing was copied into it" }
    }
    foreach ($rel in @("Program Files\Python310", "ClaudeVision", "SDI_X3\repo", "ProgramData\SDI", "Tools",
                       "Windows\System32\config\systemprofile\SDI_X3_runs", "Windows\System32\config\systemprofile\SDI_X3_exports")) { Copy-Folder $rel }
}
if (-not (Test-Path $Python)) { Stop-Here "Python isn't at $Python" }
if (-not (Test-Path $Check)) { Stop-Here "$Check isn't there: pull and robocopy to the old server first, then run this again" }
Say "  Python: $(& $Python --version 2>&1)"

# ---- 3: the SQL Server driver the settings ask for
Say ""; Say "== SQL Server driver =="
$need = @(& $Python $Check drivers --backend $Backend 2>&1 | Where-Object { $_ -match "^ODBC Driver \d+ for SQL Server$" })
if (-not $need) { Say "  --    no setting names one" }
foreach ($d in $need) {
    if (Get-OdbcDriver -Name $d -Platform 64-bit -ErrorAction SilentlyContinue) { Say "  OK    $d is here"; continue }
    $v = [regex]::Match($d, "\d+").Value
    Write-Host "  installing $d ..."
    $w = (& winget install --id "Microsoft.msodbcsql.$v" --exact --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-String).Trim()
    if (Get-OdbcDriver -Name $d -Platform 64-bit -ErrorAction SilentlyContinue) { Say "  OK    $d installed" }
    else { Say "  FAIL  $d didn't install: $(($w -split "`n" | Select-Object -Last 2) -join ' ')" }
}

# ---- 4: what the old server runs (as you), then what the portal's own account can open from here (as SYSTEM)
& $Python $Check settings --backend $Backend --old $From --old-root $OldRoot 2>&1 | ForEach-Object { Say "$_" }
$out = "$Data\new_server_check.txt"
Remove-Item $out -ErrorAction SilentlyContinue
$task = "SDI_new_server_check"
$action = New-ScheduledTaskAction -Execute $Python -Argument "`"$Check`" access --backend `"$Backend`" --out `"$out`""
Register-ScheduledTask -TaskName $task -Action $action -User "SYSTEM" -RunLevel Highest -Force | Out-Null
Start-ScheduledTask -TaskName $task
for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Seconds 2
    if ((Test-Path $out) -and (Select-String -Path $out -Pattern "^-- end --" -Quiet)) { break }
}
Unregister-ScheduledTask -TaskName $task -Confirm:$false
if (Test-Path $out) { Get-Content $out | Where-Object { $_ -ne "-- end --" } | ForEach-Object { Say $_ } } else { Say "FAIL  the check as SYSTEM gave no result" }
Say ""; Say "Nothing has been started on this machine, and nothing was changed on the old server."
Finish
