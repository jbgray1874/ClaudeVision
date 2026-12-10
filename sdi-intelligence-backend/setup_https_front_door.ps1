<#
HTTPS for the SDI Intelligence portal (SCRUM-410), with the portal itself untouched.

Caddy (one program file, run as its own Windows service "SDICaddy") answers https:// on port 443 and passes every request
to the portal on 127.0.0.1:8071. The portal, its service (SDIIntelligence), port 8071, the scheduled emails and the
Excel links do not change, and http://10.0.0.5:8071 keeps working. Nothing listens on port 80.

Certificate: the domain has no certificate authority of its own (certutil -TCAInfo: "No CA's listed"; the old
SERVER2K8-CA expired in 2016), so Caddy runs its own: a root certificate (10 years) that signs short-lived certificates
for sdi-app01.sdi.local, sdi-app01 and 10.0.0.5, renewed by Caddy itself. Give the root to the PCs once, by Group Policy
(the steps are printed at the end), and browsers show the padlock with no warning.

Run on the server (SDI-APP01), in an administrator PowerShell:
    powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sdi-intelligence-backend\setup_https_front_door.ps1
Safe to run again (it reconfigures in place). Undo: the same with -Undo (removes the service and the firewall rule;
the portal is untouched). Port 443 already taken by something else: run with -Port 8443.

If the server can't reach GitHub, download these two files on your PC and copy them into \\10.0.0.5\c$\SDI_Caddy,
then run again:
    https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_windows_amd64.zip
    https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_checksums.txt
#>
param([int]$Port = 443, [switch]$Undo)

$ErrorActionPreference = "Continue"
$Dir   = "C:\SDI_Caddy"
$Nssm  = "C:\Tools\nssm.exe"
$Svc   = "SDICaddy"
$Rule  = "SDI Intelligence HTTPS"
$Ver   = "2.8.4"
$Names = @("sdi-app01.sdi.local", "sdi-app01", "10.0.0.5")
$Back  = "127.0.0.1:8071"

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12   # Caddy and GitHub need TLS 1.2
function Say($t) { Write-Host $t }
function Stop-Here($t) { Write-Host ""; Write-Host "STOPPED: $t" -ForegroundColor Red; exit 1 }

if (-not (Test-Path $Nssm)) { Stop-Here "NSSM isn't at $Nssm (it runs the portal's own service)." }

if ($Undo) {
    if (Get-Service $Svc -ErrorAction SilentlyContinue) {
        & $Nssm stop $Svc | Out-Null
        & $Nssm remove $Svc confirm | Out-Null
        Say "Removed the $Svc service."
    }
    Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Say "Removed the firewall rule. The portal on http://10.0.0.5:8071 is unchanged."
    exit 0
}

Say "HTTPS front door for the SDI Intelligence portal"
Say "------------------------------------------------"

# 1. The portal must be answering on 8071 (we pass requests to it).
$portal = Get-NetTCPConnection -LocalPort 8071 -State Listen -ErrorAction SilentlyContinue
if (-not $portal) { Stop-Here "Nothing is listening on port 8071. Start the SDIIntelligence service first." }
Say "  portal: listening on 8071"

# 2. Re-run: stop our own service first, so its port doesn't count as taken.
$had = Get-Service $Svc -ErrorAction SilentlyContinue
if ($had) { & $Nssm stop $Svc | Out-Null; Start-Sleep 2 }
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busy) {
    $pn = (Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    if ($had) { & $Nssm start $Svc | Out-Null }
    Stop-Here "Port $Port is already used by $pn (process $($busy.OwningProcess)). Run again with -Port 8443."
}
Say "  port $Port`: free"

# 3. Caddy itself: the official release, checked against its published SHA-512 checksum.
New-Item -ItemType Directory -Force $Dir, "$Dir\data" | Out-Null
# The certificate authority's private key lives in data: only SYSTEM (the service) and Administrators may read it.
icacls "$Dir\data" /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
$exe = "$Dir\caddy.exe"
if (-not (Test-Path $exe)) {
    $base = "https://github.com/caddyserver/caddy/releases/download/v$Ver"
    $zipName = "caddy_${Ver}_windows_amd64.zip"
    $sumName = "caddy_${Ver}_checksums.txt"
    foreach ($f in @($zipName, $sumName)) {
        if (-not (Test-Path "$Dir\$f")) {
            try { Invoke-WebRequest "$base/$f" -OutFile "$Dir\$f" -UseBasicParsing -ErrorAction Stop }
            catch { Stop-Here "Couldn't download $f ($($_.Exception.Message)). Download it on your PC from $base/$f, copy it into \\10.0.0.5\c$\SDI_Caddy and run this again." }
        }
    }
    $line = Get-Content "$Dir\$sumName" | Where-Object { $_ -match [regex]::Escape($zipName) } | Select-Object -First 1
    $want = ($line -split '\s+')[0]
    $got = (Get-FileHash "$Dir\$zipName" -Algorithm SHA512).Hash
    if (-not $want -or $want.ToLower() -ne $got.ToLower()) {
        Remove-Item "$Dir\$zipName" -Force
        Stop-Here "$zipName didn't match Caddy's published checksum, so it was deleted and nothing was installed. Run again."
    }
    Expand-Archive "$Dir\$zipName" -DestinationPath "$Dir\unzip" -Force
    Copy-Item "$Dir\unzip\caddy.exe" $exe -Force
    Say "  Caddy $Ver`: downloaded and checksum checked"
} else {
    Say "  Caddy: already in $Dir"
}

# 4. Its settings: HTTPS only (no port 80), its own certificate authority, pass everything to the portal.
$sites = ($Names | ForEach-Object { "https://$($_):$Port" }) -join ", "
$data = ($Dir -replace '\\', '/') + "/data"
$caddyfile = @"
# SDI Intelligence portal over HTTPS (SCRUM-410). Written by setup_https_front_door.ps1 - run that again to change it.
{
	admin off
	auto_https disable_redirects
	skip_install_trust
	persist_config off
	storage file_system {
		root $data
	}
}

$sites {
	tls internal
	reverse_proxy $Back
}
"@
Set-Content "$Dir\Caddyfile" $caddyfile -Encoding Ascii
$v = Start-Process $exe -ArgumentList "validate --config $Dir\Caddyfile --adapter caddyfile" -Wait -NoNewWindow -PassThru `
        -RedirectStandardError "$Dir\validate.log" -RedirectStandardOutput "$Dir\validate.out"
if ($v.ExitCode -ne 0) { Get-Content "$Dir\validate.log" -Tail 6; Stop-Here "Caddy's settings didn't validate (above). Nothing was started." }
Say "  settings: valid ($($Names -join ', ') on port $Port -> portal on $Back)"

# 5. Its own Windows service, started with Windows, logging to C:\SDI_Caddy\caddy.log.
if (-not $had) { & $Nssm install $Svc $exe | Out-Null }
& $Nssm set $Svc Application $exe | Out-Null
& $Nssm set $Svc AppParameters "run --config $Dir\Caddyfile --adapter caddyfile" | Out-Null
& $Nssm set $Svc AppDirectory $Dir | Out-Null
& $Nssm set $Svc DisplayName "SDI Intelligence HTTPS (Caddy)" | Out-Null
& $Nssm set $Svc Description "Serves the SDI Intelligence portal over HTTPS and passes requests to it on $Back (SCRUM-410)." | Out-Null
& $Nssm set $Svc Start SERVICE_AUTO_START | Out-Null
& $Nssm set $Svc AppStdout "$Dir\caddy.log" | Out-Null
& $Nssm set $Svc AppStderr "$Dir\caddy.log" | Out-Null
& $Nssm set $Svc AppRotateFiles 1 | Out-Null
& $Nssm set $Svc AppRotateBytes 10485760 | Out-Null
& $Nssm start $Svc | Out-Null

# 6. Let the PCs in on that port (domain and private networks only).
Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Domain,Private | Out-Null
Say "  firewall: port $Port open to the domain"

# 7. The root certificate Caddy made, trusted on this server too (so the test below, and a browser here, work).
$root = "$Dir\data\pki\authorities\local\root.crt"
for ($i = 0; $i -lt 30 -and -not (Test-Path $root); $i++) { Start-Sleep 1 }
if (-not (Test-Path $root)) { Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue; Stop-Here "Caddy didn't start (its log is above)." }
$crt = "$Dir\SDI-Intelligence-root.crt"
Copy-Item $root $crt -Force
Import-Certificate -FilePath $crt -CertStoreLocation Cert:\LocalMachine\Root | Out-Null

# 8. Test it end to end.
$hostPart = if ($Port -eq 443) { "sdi-app01.sdi.local" } else { "sdi-app01.sdi.local:$Port" }
$url = "https://$hostPart/"
$ok = $false
for ($i = 0; $i -lt 20 -and -not $ok; $i++) {
    try { $r = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 10 -ErrorAction Stop; $ok = ($r.StatusCode -eq 200) }
    catch { $last = $_.Exception.Message; Start-Sleep 1 }
}
if (-not $ok) { Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue; Stop-Here "$url didn't answer ($last). Undo with -Undo if needed; the portal on 8071 is unaffected." }

Say ""
Write-Host "DONE: $url answers over HTTPS (portal behind it unchanged; http://10.0.0.5:8071 still works)." -ForegroundColor Green
Say ""
Say "Last step, once: give the PCs the root certificate, so browsers trust it with no warning."
Say "  File:  \\10.0.0.5\c$\SDI_Caddy\SDI-Intelligence-root.crt"
Say "  On the domain controller (sdi-dc01): Group Policy Management -> Default Domain Policy -> Edit ->"
Say "  Computer Configuration -> Policies -> Windows Settings -> Security Settings -> Public Key Policies ->"
Say "  Trusted Root Certification Authorities -> right-click, Import -> that file."
Say "  PCs pick it up within 90 minutes, or straight away after:  gpupdate /force"
Say ""
Say "Undo: powershell -ExecutionPolicy Bypass -File $PSCommandPath -Undo"
