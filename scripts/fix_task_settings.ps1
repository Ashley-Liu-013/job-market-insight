$t = Get-ScheduledTask -TaskName JobMarketInsight
$t.Settings.WakeToRun = $true
$t.Settings.DisallowStartIfOnBatteries = $false
$t.Settings.StopIfGoingOnBatteries = $false
$t.Settings.StartWhenAvailable = $true
Set-ScheduledTask -TaskName JobMarketInsight -Settings $t.Settings | Out-Null

$t2 = Get-ScheduledTask -TaskName JobMarketInsight
Write-Output ("WakeToRun: " + $t2.Settings.WakeToRun)
Write-Output ("DisallowStartIfOnBatteries: " + $t2.Settings.DisallowStartIfOnBatteries)
Write-Output ("StopIfGoingOnBatteries: " + $t2.Settings.StopIfGoingOnBatteries)
Write-Output ("StartWhenAvailable: " + $t2.Settings.StartWhenAvailable)
