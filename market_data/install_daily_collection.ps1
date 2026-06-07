param(
  [string]$TaskName = "InvestmentMarketDataDaily",
  [string]$At = "17:30"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$runner = Join-Path $root "run_collect.ps1"

if (-not (Test-Path $runner)) {
  throw "Cannot find runner: $runner"
}

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$runner`""
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description "Daily market data collection for local investment training CSV files." -Force | Out-Null

Write-Output "Installed scheduled task: $TaskName at $At"
Write-Output "CSV files will be written to: $root\data\latest"

