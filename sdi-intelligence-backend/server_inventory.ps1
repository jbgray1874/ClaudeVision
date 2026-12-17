<#
server_inventory.ps1 - READ ONLY. Lists everything SDI Intelligence uses on this server, for the move to a new server
(17 Dec). Nothing is changed. No secret is printed: .env and the Sage X3 settings show their key NAMES only.

  powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sdi-intelligence-backend\server_inventory.ps1

Writes C:\ProgramData\SDI\server_inventory_<date>.txt as well as the screen.
#>
$ErrorActionPreference = "SilentlyContinue"
$out = "C:\ProgramData\SDI\server_inventory_$(Get-Date -Format yyyy-MM-dd_HHmm).txt"
$lines = New-Object System.Collections.Generic.List[string]
function Say($t) { $lines.Add($t); Write-Host $t }
function Head($t) { Say ""; Say "== $t ==" }

Head "Machine"
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
Say "Name $env:COMPUTERNAME | domain $($cs.Domain) | $($os.Caption) $($os.Version) | RAM $([math]::Round($cs.TotalPhysicalMemory/1GB,1)) GB | CPUs $($cs.NumberOfLogicalProcessors)"
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" } | ForEach-Object { Say "IP $($_.IPAddress)/$($_.PrefixLength) on $($_.InterfaceAlias)" }
Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object { Say "Disk $($_.DeviceID) $([math]::Round($_.Size/1GB)) GB, $([math]::Round($_.FreeSpace/1GB)) GB free" }

Head "Services (not Microsoft's) - name, state, start, account, program"
Get-CimInstance Win32_Service | Where-Object { $_.PathName -and $_.PathName -notmatch "\\Windows\\|Microsoft|VMware|svchost" } |
  Sort-Object Name | ForEach-Object { Say ("{0} | {1} | {2} | {3} | {4}" -f $_.Name, $_.State, $_.StartMode, $_.StartName, $_.PathName) }
foreach ($svc in "SDIIntelligence", "SDICaddy") {
  $p = "HKLM:\SYSTEM\CurrentControlSet\Services\$svc\Parameters"
  if (Test-Path $p) { $v = Get-ItemProperty $p; Say "NSSM ${svc}: $($v.Application) $($v.AppParameters) (in $($v.AppDirectory))" }
}
Get-Service WAPCSvc, WAPCUpdaterSvc | ForEach-Object { Say "App Proxy connector: $($_.Name) $($_.Status)" }

Head "Scheduled tasks (not Microsoft's) - name, schedule, runs as, command"
Get-ScheduledTask | Where-Object { $_.TaskPath -notlike "\Microsoft\*" } | ForEach-Object {
  $i = $_ | Get-ScheduledTaskInfo
  $a = ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join " ; "
  $t = ($_.Triggers | ForEach-Object { $_.CimClass.CimClassName -replace "MSFT_Task", "" -replace "Trigger", "" }) -join ","
  Say ("{0}{1} | {2} | {3} | last {4} result {5} | {6}" -f $_.TaskPath, $_.TaskName, $t, $_.Principal.UserId, $i.LastRunTime, $i.LastTaskResult, $a)
}

Head "Listening ports (TCP) and their programs"
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -lt 49152 } | Sort-Object LocalPort -Unique | ForEach-Object {
  $p = Get-Process -Id $_.OwningProcess; Say "$($_.LocalAddress):$($_.LocalPort) $($p.ProcessName)"
}

Head "Firewall rules named SDI / Caddy / Intelligence"
Get-NetFirewallRule | Where-Object { $_.DisplayName -match "SDI|Caddy|Intelligence|8071|8443" } | ForEach-Object { Say "$($_.DisplayName) | $($_.Direction) | $($_.Action) | enabled $($_.Enabled)" }

Head "Folders (size, files)"
foreach ($d in "C:\ClaudeVision", "C:\SDI_X3", "C:\ProgramData\SDI", "C:\SDI_Caddy", "C:\Tools") {
  if (Test-Path $d) {
    $f = Get-ChildItem $d -Recurse -File -Force
    Say ("{0}: {1:N0} MB, {2:N0} files" -f $d, (($f | Measure-Object Length -Sum).Sum / 1MB), $f.Count)
  } else { Say "${d}: not here" }
}
if (Test-Path "C:\ProgramData\SDI") {
  Get-ChildItem "C:\ProgramData\SDI" -Directory | ForEach-Object {
    $f = Get-ChildItem $_.FullName -Recurse -File -Force
    Say ("  {0}: {1:N0} MB, {2:N0} files" -f $_.Name, (($f | Measure-Object Length -Sum).Sum / 1MB), $f.Count)
  }
  Get-ChildItem "C:\ProgramData\SDI" -File | ForEach-Object { Say "  file: $($_.Name)" }
}

Head "Settings files - key NAMES only (no values)"
foreach ($f in "C:\ClaudeVision\sdi-intelligence-backend\.env", "C:\ClaudeVision\sdi-intelligence-backend\env\common.env") {
  if (Test-Path $f) {
    $k = Get-Content $f | Where-Object { $_ -match "^\s*[A-Za-z_][A-Za-z0-9_]*\s*=" } | ForEach-Object { ($_ -split "=", 2)[0].Trim() }
    Say "${f}: $($k -join ', ')"
  }
}
foreach ($f in "C:\ProgramData\SDI\x3_api.json", "C:\ProgramData\SDI\x3_load.json") { if (Test-Path $f) { Say "${f}: present (secrets - copy, never print)" } }

Head "Python and ODBC"
foreach ($p in "C:\Program Files\Python310\python.exe", "C:\ClaudeVision\sdi-intelligence-backend\.venv\Scripts\python.exe") {
  if (Test-Path $p) { Say "${p}: $(& $p --version 2>&1)" }
}
$pip = "C:\ClaudeVision\sdi-intelligence-backend\.venv\Scripts\python.exe"
if (Test-Path $pip) { Say "venv packages: $((& $pip -m pip freeze 2>$null) -join ' ')" }
Get-OdbcDriver | Where-Object { $_.Name -match "SQL" } | ForEach-Object { Say "ODBC: $($_.Name) ($($_.Platform))" }

Head "Certificates (machine) - SDI / Caddy"
Get-ChildItem Cert:\LocalMachine\Root, Cert:\LocalMachine\My | Where-Object { $_.Subject -match "SDI|Caddy" } |
  ForEach-Object { Say "$($_.PSParentPath -replace '.*::', '') | $($_.Subject) | $($_.Thumbprint) | to $($_.NotAfter)" }

Head "Hosts file entries"
Get-Content "$env:windir\System32\drivers\etc\hosts" | Where-Object { $_ -match "^\s*\d" } | ForEach-Object { Say $_ }

Head "Mapped / used shares (net use)"
net use 2>$null | Where-Object { $_ -match "\\\\" } | ForEach-Object { Say $_.Trim() }

$lines | Set-Content -Path $out -Encoding UTF8
Write-Host ""
Write-Host "Saved: $out"
