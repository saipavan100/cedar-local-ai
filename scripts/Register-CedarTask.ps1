# Registers (or replaces) the "Cedar Local AI" scheduled task for the current user.
# Triggers: sign-in (30 s delay), screen unlock, and wake from sleep.
# Start-Cedar.ps1 is idempotent: it starts Ollama/API only if they are down,
# then opens the dashboard.
$ErrorActionPreference = "Stop"
$TaskName = "Cedar Local AI"
$Script = Join-Path (Split-Path $PSScriptRoot -Parent) "Start-Cedar.ps1"
$User = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Script`"" `
    -WorkingDirectory (Split-Path $Script -Parent)

$logon = New-ScheduledTaskTrigger -AtLogOn -User $User
$logon.Delay = "PT30S"

$unlockClass = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskSessionStateChangeTrigger
$unlock = New-CimInstance -CimClass $unlockClass -ClientOnly
$unlock.StateChange = 8   # TASK_SESSION_UNLOCK
$unlock.UserId = $User
$unlock.Enabled = $true

# Power-Troubleshooter event 1 = system resumed from sleep/hibernate.
$eventClass = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskEventTrigger
$wake = New-CimInstance -CimClass $eventClass -ClientOnly
$wake.Subscription = '<QueryList><Query Id="0" Path="System"><Select Path="System">*[System[Provider[@Name=''Microsoft-Windows-Power-Troubleshooter''] and EventID=1]]</Select></Query></QueryList>'
$wake.Delay = "PT15S"
$wake.Enabled = $true

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($logon, $unlock, $wake) `
    -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "Registered '$TaskName' with triggers: logon (+30s), unlock, wake (+15s)."
