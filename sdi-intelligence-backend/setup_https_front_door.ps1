<#
HTTPS for the SDI Intelligence portal (SCRUM-410), with the portal's code untouched.

STEP 1 (no switch): Caddy (one program file, run as its own Windows service "SDICaddy") answers https:// on port 8443
and passes every request to the portal on 127.0.0.1:8071. Nothing else changes: the portal service, port 8071, the
scheduled emails and the Excel links stay as they are, and http://10.0.0.5:8071 keeps working. Nothing listens on 80.

STEP 2 (-Forward, once the PCs trust the certificate): the old address forwards to the new one. Caddy takes over
port 8071 and the portal moves to 127.0.0.1:18071, reachable only through Caddy. On 8071:
  * a person's browser opening a page (a bookmark, an old email link) on 10.0.0.5 / sdi-app01 / sdi-app01.sdi.local
    is sent to https://sdi-app01.sdi.local:8443 with the same path (the #screen is kept by the browser);
  * everything else passes straight through, unchanged: API calls, Excel links, scripts, POSTs, frames inside a page,
    and anything from this server itself - including the Microsoft App Proxy connector (WAPCSvc) that publishes the
    portal outside, whatever host name it uses. Forwarded headers from this server are kept (trusted_proxies), so the
    portal sees the same caller details as before.

Certificate: the domain has no certificate authority of its own (certutil -TCAInfo: "No CA's listed"; the old
SERVER2K8-CA expired in 2016), so Caddy runs its own: a root (10 years) -> an intermediate (1 year) -> the certificate
for sdi-app01.sdi.local, sdi-app01 and 10.0.0.5 (90 days), each renewed by Caddy well before it ends. Its key folder is
limited to SYSTEM and Administrators. Give the root to the PCs once, by Group Policy (steps printed at the end of step 1).
11 Dec: Caddy's own defaults are a 12-hour certificate and a 7-day intermediate; the 12-hour one ran out on the server
overnight (browsers: NET::ERR_CERT_DATE_INVALID). Running this again replaces the intermediate and the certificate with
the longer ones, signed by the SAME root - so the PCs' Group Policy root stays valid and nothing changes on the PCs.

Run on the server (SDI-APP01), in an administrator PowerShell:
    step 1:  powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sdi-intelligence-backend\setup_https_front_door.ps1
    step 2:  ... setup_https_front_door.ps1 -Forward
    undo:    ... setup_https_front_door.ps1 -Undo      (puts the portal back on 8071 if step 2 ran, removes Caddy's
             service and firewall rules; the portal is then exactly as before)
    check:   ... setup_https_front_door.ps1 -Check     (changes nothing: the certificate being served and its dates,
             the intermediate and root, the service, and any errors in Caddy's log)
Safe to run again. Port 443 is TRUMPF TruTops' own nginx on this server (its clients use https://sdi-app01), so it is
left alone: the portal's HTTPS is on 8443 (-Port to change).

If the server can't reach GitHub, download these two files on your PC, copy them into \\10.0.0.5\c$\SDI_Caddy, and run
again:
    https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_windows_amd64.zip
    https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_checksums.txt
#>
param([int]$Port = 8443, [switch]$Forward, [switch]$Undo, [switch]$Check)

$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12   # Caddy and GitHub need TLS 1.2
$Dir      = "C:\SDI_Caddy"
$Nssm     = "C:\Tools\nssm.exe"
$Svc      = "SDICaddy"
$Portal   = "SDIIntelligence"
$Rule     = "SDI Intelligence HTTPS"
$RuleOld  = "SDI Intelligence old address (8071, via Caddy)"
$Ver      = "2.8.4"
$Names    = @("sdi-app01.sdi.local", "sdi-app01", "10.0.0.5")
$NewHost  = "sdi-app01.sdi.local"
$Inner    = 18071                      # the portal's own port in step 2 (8072 is left for a second service)
$Saved    = "$Dir\portal_args_before_forward.txt"
$Pki      = "$Dir\data\pki\authorities\local"
$Leaves   = "$Dir\data\certificates\local"

function Say($t) { Write-Host $t }
function Stop-Here($t) { Write-Host ""; Write-Host "STOPPED: $t" -ForegroundColor Red; exit 1 }
function Nssm-Get($svc, $what) { (((& $Nssm get $svc $what) -join "") -replace "`0", "").Trim() }
function Listening($p) { [bool](Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) }
function Wait-Listen($p, $secs) { for ($i = 0; $i -lt $secs; $i++) { if (Listening $p) { return $true }; Start-Sleep 1 }; return $false }
function Read-Cert($path) { if (Test-Path $path) { New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($path) } }
function Served-Cert {
    # The certificate a browser is given on the HTTPS port (read without trusting it, so an expired one still shows).
    try {
        $c = New-Object Net.Sockets.TcpClient("127.0.0.1", $Port)
        $s = New-Object Net.Security.SslStream($c.GetStream(), $false, { $true })
        $s.AuthenticateAsClient($NewHost)
        $x = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($s.RemoteCertificate)
        $c.Close(); return $x
    } catch { return $null }
}
function Say-Cert($label, $x) {
    if (-not $x) { Say "  $label`: none"; return }
    $left = [math]::Floor(($x.NotAfter - (Get-Date)).TotalDays)
    $state = if ($x.NotAfter -lt (Get-Date)) { "EXPIRED" } elseif ($left -lt 14) { "ends soon" } else { "ok" }
    Say ("  {0}: valid {1:dd MMM yyyy HH:mm} to {2:dd MMM yyyy HH:mm} - {3} days left ({4})" -f $label, $x.NotBefore, $x.NotAfter, $left, $state)
}

if (-not (Test-Path $Nssm)) { Stop-Here "NSSM isn't at $Nssm (it runs the portal's own service)." }
$portalArgs = Nssm-Get $Portal AppParameters
$forwardOn = $portalArgs -match "--port\s+$Inner\b"

# ---------------------------------------------------------------- CHECK (changes nothing)
if ($Check) {
    Say "HTTPS front door - check (nothing is changed)"
    Say "-----------------------------------------------------------------------------------"
    $svcNow = Get-Service $Svc -ErrorAction SilentlyContinue
    Say "  service $Svc`: $(if ($svcNow) { $svcNow.Status } else { 'not installed' }); portal on $(if ($forwardOn) { "127.0.0.1:$Inner (old address forwarded)" } else { '8071' })"
    Say-Cert "certificate served on $Port" (Served-Cert)
    Say-Cert "intermediate" (Read-Cert "$Pki\intermediate.crt")
    $r = Read-Cert "$Pki\root.crt"; Say-Cert "root" $r
    if ($r) { Say "  root thumbprint: $($r.Thumbprint) (the one the PCs trust by Group Policy)" }
    Say "  server clock: $(Get-Date -Format 'dd MMM yyyy HH:mm:ss')"
    if (Test-Path "$Dir\caddy.log") {
        $errs = Select-String -Path "$Dir\caddy.log" -Pattern '"level":"error"' -ErrorAction SilentlyContinue | Select-Object -Last 8
        Say "  errors in caddy.log: $(@($errs).Count) (last 8 shown)"
        foreach ($e in $errs) { Say ("    " + $e.Line.Substring(0, [math]::Min(300, $e.Line.Length))) }
    }
    exit 0
}

# ---------------------------------------------------------------- UNDO
if ($Undo) {
    if (Get-Service $Svc -ErrorAction SilentlyContinue) {
        & $Nssm stop $Svc | Out-Null
        & $Nssm remove $Svc confirm | Out-Null
        Say "Removed the $Svc service."
    }
    if ($forwardOn) {
        $before = if (Test-Path $Saved) { (Get-Content $Saved -Raw).Trim() } else { "app:app --host 0.0.0.0 --port 8071" }
        & $Nssm set $Portal AppParameters $before | Out-Null
        Restart-Service $Portal -Force
        if (Wait-Listen 8071 60) { Say "Portal back on port 8071 ($before)." }
        else { Say "WARNING: the portal hasn't come back on 8071 yet - check the $Portal service." }
    }
    foreach ($r in @($Rule, $RuleOld)) { Get-NetFirewallRule -DisplayName $r -ErrorAction SilentlyContinue | Remove-NetFirewallRule }
    Say "Removed Caddy's firewall rules. The portal is as it was before: http://10.0.0.5:8071."
    exit 0
}

$useForward = [bool]($Forward -or $forwardOn)
Say "HTTPS front door for the SDI Intelligence portal$(if ($useForward) { ' (with the old address forwarded)' })"
Say "-----------------------------------------------------------------------------------"

# 1. The portal must be answering (on 8071, or on 18071 once forwarding is on).
$backPort = if ($forwardOn) { $Inner } else { 8071 }
if (-not (Listening $backPort)) { Stop-Here "The portal isn't listening on port $backPort. Start the $Portal service first." }
Say "  portal: listening on $backPort"

# 2. Re-run: stop our own service first, so its ports don't count as taken.
$had = Get-Service $Svc -ErrorAction SilentlyContinue
if ($had) { & $Nssm stop $Svc | Out-Null; Start-Sleep 2 }
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busy) {
    $pn = (Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    if ($had) { & $Nssm start $Svc | Out-Null }
    Stop-Here "Port $Port is already used by $pn (process $($busy.OwningProcess)). Run again with another -Port, e.g. -Port 9443."
}
if ($Forward -and -not $forwardOn -and (Listening $Inner)) {
    if ($had) { & $Nssm start $Svc | Out-Null }
    Stop-Here "Port $Inner (the portal's new inner port) is already in use. Nothing was changed."
}
Say "  port $Port`: free"

# 3. Caddy itself: the official release, checked against its published SHA-512 checksum.
New-Item -ItemType Directory -Force $Dir, "$Dir\data" | Out-Null
# The certificate authority's private key lives in data: only SYSTEM (the service) and Administrators may read it.
icacls "$Dir\data" /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
# 3b. 11 Dec: replace Caddy's 7-day intermediate and 12-hour certificate (the defaults; the 12-hour one ran out on the
# server overnight) with a 1-year intermediate and a 90-day certificate. The root and its key are kept, so the root the
# PCs trust by Group Policy stays the same. Caddy is stopped here (step 2), so it makes the new ones when it starts.
$rootBefore = Read-Cert "$Pki\root.crt"
$int = Read-Cert "$Pki\intermediate.crt"
if ($int -and (($int.NotAfter - $int.NotBefore).TotalDays -lt 300 -or $int.NotAfter -lt (Get-Date).AddDays(30))) {
    Remove-Item "$Pki\intermediate.crt", "$Pki\intermediate.key" -Force -ErrorAction SilentlyContinue
    if (Test-Path $Leaves) { Remove-Item $Leaves -Recurse -Force -ErrorAction SilentlyContinue }
    Say "  certificates: the short-lived intermediate and certificate removed - Caddy makes 1-year / 90-day ones from the same root"
} elseif (Test-Path $Leaves) {
    $short = Get-ChildItem $Leaves -Recurse -Filter *.crt -ErrorAction SilentlyContinue | Where-Object {
        $c = Read-Cert $_.FullName; $c -and (($c.NotAfter - $c.NotBefore).TotalDays -lt 30 -or $c.NotAfter -lt (Get-Date).AddDays(14)) }
    if ($short) { Remove-Item $Leaves -Recurse -Force -ErrorAction SilentlyContinue; Say "  certificates: the short-lived certificate removed - Caddy makes a 90-day one" }
}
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

# 4. Its settings.
function Write-Caddyfile($withForward) {
    $back = if ($withForward) { "127.0.0.1:$Inner" } else { "127.0.0.1:8071" }
    $sites = ($Names | ForEach-Object { "https://$($_):$Port" }) -join ", "
    $data = ($Dir -replace '\\', '/') + "/data"
    $hostList = $Names -join " "
    $target = if ($Port -eq 443) { $NewHost } else { "$($NewHost):$Port" }
    # 2 Jan 2027: where the Sage X3 pages run (new_server_switch.py writes sage_pages.caddy; no such file: the portal here).
    $sage = if ($withForward) { "import $($Dir -replace '\\', '/')/sage_pages*.caddy`n`t" } else { "" }
    $old = ""
    $trust = ""
    if ($withForward) {
        $trust = @"

	servers :8071 {
		trusted_proxies static 127.0.0.1/32 ::1/128 10.0.0.5/32
	}
"@
        $old = @"

# The old address: a person's browser opening a page is sent to the new one; everything else passes through.
http://:8071 {
	@browser {
		method GET
		header Sec-Fetch-Mode navigate
		header Sec-Fetch-Dest document
		host $hostList
		not remote_ip 127.0.0.1/32 ::1/128 10.0.0.5/32
		not path /api/* /auth/*
	}
	redir @browser https://$target{uri} 302
	${sage}reverse_proxy $back
}
"@
    }
    $text = @"
# SDI Intelligence portal over HTTPS (SCRUM-410). Written by setup_https_front_door.ps1 - run that again to change it.
{
	admin off
	auto_https disable_redirects
	skip_install_trust
	persist_config off
	storage file_system {
		root $data
	}
	pki {
		ca local {
			intermediate_lifetime 365d
		}
	}$trust
}

$sites {
	tls {
		issuer internal {
			lifetime 90d
		}
	}
	${sage}reverse_proxy $back
}
$old
"@
    Set-Content "$Dir\Caddyfile" $text -Encoding Ascii
    $v = Start-Process $exe -ArgumentList "validate --config $Dir\Caddyfile --adapter caddyfile" -Wait -NoNewWindow -PassThru `
            -RedirectStandardError "$Dir\validate.log" -RedirectStandardOutput "$Dir\validate.out"
    return ($v.ExitCode -eq 0)
}

if (-not (Write-Caddyfile $useForward)) {
    Get-Content "$Dir\validate.log" -Tail 6
    if ($had) { & $Nssm start $Svc | Out-Null }
    Stop-Here "Caddy's settings didn't validate (above). Nothing was changed."
}
Say "  settings: valid ($($Names -join ', ') on port $Port$(if ($useForward) { "; old address 8071 forwarded; portal on 127.0.0.1:$Inner" } else { ' -> portal on 127.0.0.1:8071' }))"

# 5. Step 2 only, first time: move the portal to its inner port (it's then reached only through Caddy).
if ($Forward -and -not $forwardOn) {
    Set-Content $Saved $portalArgs -Encoding Ascii
    $newArgs = ($portalArgs -replace '--host\s+\S+', '--host 127.0.0.1') -replace '--port\s+8071\b', "--port $Inner"
    if ($newArgs -notmatch "--port\s+$Inner\b") {
        Write-Caddyfile $false | Out-Null
        if ($had) { & $Nssm start $Svc | Out-Null }
        Stop-Here "Couldn't find '--port 8071' in the portal's start-up options ($portalArgs). Nothing was changed."
    }
    & $Nssm set $Portal AppParameters $newArgs | Out-Null
    Restart-Service $Portal -Force
    if (-not (Wait-Listen $Inner 90)) {
        & $Nssm set $Portal AppParameters $portalArgs | Out-Null
        Restart-Service $Portal -Force
        Write-Caddyfile $false | Out-Null
        if ($had) { & $Nssm start $Svc | Out-Null }
        Stop-Here "The portal didn't start on port $Inner, so it was put back on 8071 as before."
    }
    Say "  portal: moved to 127.0.0.1:$Inner (was: $portalArgs; saved in $Saved)"
}

# 6. Its own Windows service, started with Windows, logging to C:\SDI_Caddy\caddy.log.
if (-not $had) { & $Nssm install $Svc $exe | Out-Null }
& $Nssm set $Svc Application $exe | Out-Null
& $Nssm set $Svc AppParameters "run --config $Dir\Caddyfile --adapter caddyfile" | Out-Null
& $Nssm set $Svc AppDirectory $Dir | Out-Null
& $Nssm set $Svc DisplayName "SDI Intelligence HTTPS (Caddy)" | Out-Null
& $Nssm set $Svc Description "Serves the SDI Intelligence portal over HTTPS (SCRUM-410)." | Out-Null
& $Nssm set $Svc Start SERVICE_AUTO_START | Out-Null
& $Nssm set $Svc AppStdout "$Dir\caddy.log" | Out-Null
& $Nssm set $Svc AppStderr "$Dir\caddy.log" | Out-Null
& $Nssm set $Svc AppRotateFiles 1 | Out-Null
& $Nssm set $Svc AppRotateBytes 10485760 | Out-Null
& $Nssm start $Svc | Out-Null

# 7. Let the PCs in (domain and private networks only).
Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Domain,Private | Out-Null
if ($useForward -and -not (Get-NetFirewallRule -DisplayName $RuleOld -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $RuleOld -Direction Inbound -Protocol TCP -LocalPort 8071 -Action Allow -Profile Domain,Private | Out-Null
}
Say "  firewall: port $Port$(if ($useForward) { ' and 8071' }) open to the domain"

# 8. The root certificate Caddy made, trusted on this server too (so the test below, and a browser here, work).
$root = "$Dir\data\pki\authorities\local\root.crt"
for ($i = 0; $i -lt 30 -and -not (Test-Path $root); $i++) { Start-Sleep 1 }
if (-not (Test-Path $root)) { Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue; Stop-Here "Caddy didn't start (its log is above)." }
$crt = "$Dir\SDI-Intelligence-root.crt"
$rootNow = Read-Cert $root
if ($rootBefore -and $rootNow -and $rootBefore.Thumbprint -ne $rootNow.Thumbprint) {
    Say "WARNING: the root certificate changed ($($rootBefore.Thumbprint) -> $($rootNow.Thumbprint)) - the Group Policy needs the new file."
}
Copy-Item $root $crt -Force
Import-Certificate -FilePath $crt -CertStoreLocation Cert:\LocalMachine\Root | Out-Null

# 9. Test it end to end.
function Ok($u) {
    $err = ""
    for ($i = 0; $i -lt 20; $i++) {
        try { $r = Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 10 -MaximumRedirection 0 -ErrorAction Stop; if ($r.StatusCode -eq 200) { return "" } }
        catch { $err = $_.Exception.Message }
        Start-Sleep 1
    }
    return $err
}
$hostPart = if ($Port -eq 443) { $NewHost } else { "$($NewHost):$Port" }
$url = "https://$hostPart/"
$e = Ok $url
if ($e) { Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue; Stop-Here "$url didn't answer ($e). Undo with -Undo if needed." }
if ($useForward) {
    $e = Ok "http://10.0.0.5:8071/"
    if ($e) { Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue; Stop-Here "http://10.0.0.5:8071/ didn't pass through ($e). Undo with -Undo." }
}

$served = $null
for ($i = 0; $i -lt 20 -and -not $served; $i++) { $served = Served-Cert; if (-not $served) { Start-Sleep 1 } }
Say-Cert "certificate served" $served
if ($served -and $served.NotAfter -lt (Get-Date).AddDays(14)) {
    Get-Content "$Dir\caddy.log" -Tail 15 -ErrorAction SilentlyContinue
    Stop-Here "The certificate being served ends within 14 days - see Caddy's log above."
}
Say ""
Write-Host "DONE: $url answers over HTTPS." -ForegroundColor Green
if ($useForward) {
    Say "Old address: a browser opening http://10.0.0.5:8071 (or sdi-app01:8071) is sent to $url, same screen."
    Say "Excel links, scripts, the external (App Proxy) address and anything from this server pass straight through."
    Say "Test from your PC: open http://10.0.0.5:8071/#csorders - it should land on $($url)#csorders."
} else {
    Say "The portal behind it is unchanged; http://10.0.0.5:8071 still works as before."
    Say ""
    Say "Next, once (done 11 Dec by Group Policy 'SDI Intelligence certificate' - skip if so): give the PCs the root certificate."
    Say "  File:  \\10.0.0.5\c$\SDI_Caddy\SDI-Intelligence-root.crt"
    Say "  On the domain controller (sdi-dc01): Group Policy Management -> Default Domain Policy -> Edit ->"
    Say "  Computer Configuration -> Policies -> Windows Settings -> Security Settings -> Public Key Policies ->"
    Say "  Trusted Root Certification Authorities -> right-click, Import -> that file."
    Say "  PCs pick it up within 90 minutes, or straight away after:  gpupdate /force"
    Say "Then, to forward the old address:  powershell -ExecutionPolicy Bypass -File $PSCommandPath -Forward"
}
Say ""
Say "Undo: powershell -ExecutionPolicy Bypass -File $PSCommandPath -Undo"
