$ErrorActionPreference = 'Stop'
$taskName = 'JobMarketInsight'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$bat = Join-Path $scriptDir 'run_scheduled.bat'

# 1. remove old (possibly corrupted) task
Write-Output 'Removing old task...'
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue

# 2. recreate: daily 02:00, run as current user (interactive logon),
#    StartWhenAvailable handles missed runs after wake/boot
$action = New-ScheduledTaskAction -Execute $bat
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -WakeToRun `
    -DontStopIfGoingOnBatteries `
    -AllowStartIfOnBatteries `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Description 'Daily job-market data collection (zhaopin + clean + archive)' | Out-Null

# 3. verify
$t = Get-ScheduledTask -TaskName $taskName
$info = $t | Get-ScheduledTaskInfo
Write-Output ('--- reinstalled ---')
Write-Output ('State:              ' + $t.State)
Write-Output ('NextRun:            ' + $info.NextRunTime)
Write-Output ('WakeToRun:          ' + $t.Settings.WakeToRun)
Write-Output ('StartWhenAvailable: ' + $t.Settings.StartWhenAvailable)
Write-Output ('BatteryAllowed:     ' + (-not $t.Settings.DisallowStartIfOnBatteries))
