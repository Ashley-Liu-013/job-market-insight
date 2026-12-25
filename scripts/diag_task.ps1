$ErrorActionPreference = 'SilentlyContinue'

Write-Output '===== 1. TaskScheduler events for JobMarketInsight (last 4 days) ====='
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-TaskScheduler/Operational'; StartTime=(Get-Date).AddDays(-4)} |
  Where-Object { $_.Message -match 'JobMarketInsight' } |
  Select-Object -First 25 TimeCreated, Id, @{N='Msg';E={$_.Message.Substring(0,[Math]::Min(90,$_.Message.Length))}} |
  Format-Table -AutoSize | Out-String -Width 200

Write-Output '===== 2. Kernel-Power events (sleep/wake) last 4 days ====='
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; StartTime=(Get-Date).AddDays(-4)} |
  Where-Object { $_.Id -in 42,107,109,131,1,13 } |
  Select-Object -First 30 TimeCreated, Id |
  Format-Table -AutoSize | Out-String -Width 150

Write-Output '===== 3. Boot/shutdown events (6005=boot, 6006=clean shutdown, 6008=dirty) ====='
Get-WinEvent -FilterHashtable @{LogName='System'; Id=6005,6006,6008; StartTime=(Get-Date).AddDays(-4)} |
  Select-Object -First 15 TimeCreated, Id |
  Format-Table -AutoSize | Out-String -Width 150
