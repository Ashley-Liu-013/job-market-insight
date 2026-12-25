$OutputEncoding = [System.Text.Encoding]::GetEncoding(936)
[Console]::OutputEncoding = [System.Text.Encoding]::GetEncoding(936)
$task = Get-ScheduledTask -TaskName JobMarketInsight
$info = $task | Get-ScheduledTaskInfo
$stateMap = @{Ready='已启用'; Running='运行中'; Disabled='已禁用'}
$state = $stateMap[$task.State.ToString()]
if (-not $state) { $state = $task.State.ToString() }
$result = if ($info.LastTaskResult -eq 0) { '成功(0)' } else { $info.LastTaskResult }
Write-Output ('任务名: ' + $task.TaskName)
Write-Output ('计划任务状态: ' + $state)
Write-Output ('上次运行时间: ' + $info.LastRunTime)
Write-Output ('上次结果: ' + $result)
Write-Output ('下次运行时间: ' + $info.NextRunTime)
