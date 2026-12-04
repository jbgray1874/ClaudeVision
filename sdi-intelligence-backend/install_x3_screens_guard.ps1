# install_x3_screens_guard.ps1 - 4 Dec 2026
#
# The Sage X3 screens (Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate -> X3, Commercial Invoices,
# Daily Sales, Regional Revenue, Tracker) showed {"detail":"Not Found"} three times: a portal deploy copied an app.py
# without their lines. This registers a scheduled task, "SDI X3 screens guard", that every 5 minutes runs
#     add_live_orders_to_portal.py --heal
# which does nothing when all is well; if anything of ours is missing it puts it back (with backups, never .env) and
# restarts SDIIntelligence only when app.py changed. Each repair is logged in C:\ProgramData\SDI\x3_screens_heal.log.
#
# Run once, in the server window as administrator:
#     powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sdi-intelligence-backend\install_x3_screens_guard.ps1
# Run it again to replace the task; to remove it:  Unregister-ScheduledTask -TaskName "SDI X3 screens guard"

$python = "C:\Program Files\Python310\python.exe"
$script = "C:\SDI_X3\repo\sdi-intelligence-backend\add_live_orders_to_portal.py"
if (-not (Test-Path $python)) { throw "Python not found at $python - run this on the server (10.0.0.5)" }
if (-not (Test-Path $script)) { throw "Not found: $script - pull and robocopy the repo first" }

$action    = New-ScheduledTaskAction -Execute $python -Argument "`"$script`" --heal" -WorkingDirectory "C:\SDI_X3\repo\sdi-intelligence-backend"
$trigger   = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings  = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -StartWhenAvailable
Register-ScheduledTask -TaskName "SDI X3 screens guard" -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description "Puts the Sage X3 screens back in the SDI Intelligence portal if a deploy removed them (add_live_orders_to_portal.py --heal). Log: C:\ProgramData\SDI\x3_screens_heal.log" -Force | Out-Null
Write-Host "Installed: 'SDI X3 screens guard' runs every 5 minutes. Repairs are logged in C:\ProgramData\SDI\x3_screens_heal.log"
