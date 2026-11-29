# Register a Windows scheduled task that runs Daily Ink every morning.
#   powershell -ExecutionPolicy Bypass -File deploy\windows\install-task.ps1 -Time 06:30
# The time is the PC's local time. Remove with:
#   Unregister-ScheduledTask -TaskName "Daily Ink" -Confirm:$false
param([string]$Time = "06:30")
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$script = Join-Path $repo "deploy\windows\run.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`"" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
# Run when the PC wakes if it was asleep or off at the scheduled time; allow on battery.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
Register-ScheduledTask -TaskName "Daily Ink" -Action $action -Trigger $trigger -Settings $settings `
  -Description "Builds and sends the Daily Ink morning paper" -Force | Out-Null
Write-Host "Scheduled 'Daily Ink' daily at $Time. Test now with: Start-ScheduledTask -TaskName 'Daily Ink'"
