param(
  [switch]$KeepGeneratedData = $false,
  [switch]$RemoveNodeModules = $false,
  [switch]$RemoveWorkspace = $false,
  [switch]$Yes = $false,
  [switch]$DryRun = $false
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = [System.IO.Path]::GetFullPath((Split-Path -Parent $scriptDir))
$electronRoot = Join-Path $repoRoot "electron-app"

function Write-Step {
  param([string]$Message)
  Write-Output "[uninstall] $Message"
}

function Test-InRepo {
  param([string]$Path)
  $full = [System.IO.Path]::GetFullPath($Path)
  $rootWithSlash = $repoRoot.TrimEnd('\') + '\'
  if ($full -ne $repoRoot -and -not $full.StartsWith($rootWithSlash, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to remove path outside repository: $full"
  }
  return $full
}

function Remove-SafePath {
  param([string]$Path)
  $full = Test-InRepo $Path
  if (-not (Test-Path -LiteralPath $full)) {
    return
  }
  if ($DryRun) {
    Write-Step "Would remove $full"
  } else {
    Remove-Item -LiteralPath $full -Recurse -Force -ErrorAction SilentlyContinue
    Write-Step "Removed $full"
  }
}

function Remove-Shortcut {
  param([string]$Path)
  if (Test-Path -LiteralPath $Path) {
    if ($DryRun) {
      Write-Step "Would remove shortcut $Path"
    } else {
      Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
      Write-Step "Removed shortcut $Path"
    }
  }
}

Write-Step "Repository root: $repoRoot"

Get-Process electron -ErrorAction SilentlyContinue |
  Where-Object { $_.Path -and $_.Path.StartsWith($electronRoot, [System.StringComparison]::OrdinalIgnoreCase) } |
  ForEach-Object {
    if ($DryRun) {
      Write-Step "Would stop process $($_.Id) $($_.ProcessName)"
    } else {
      Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
      Write-Step "Stopped process $($_.Id) $($_.ProcessName)"
    }
  }

foreach ($taskName in @("InvestmentMarketDataDaily", "InvestmentIntelDaily", "InvestmentLabDailyEvents")) {
  $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
  if ($task) {
    if ($DryRun) {
      Write-Step "Would unregister scheduled task $taskName"
    } else {
      Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
      Write-Step "Unregistered scheduled task $taskName"
    }
  }
}

$desktop = [Environment]::GetFolderPath("DesktopDirectory")
Remove-Shortcut (Join-Path $desktop "Investment Lab.lnk")
$publicRoot = $env:PUBLIC
if ([string]::IsNullOrWhiteSpace($publicRoot)) {
  $systemDrive = if ([string]::IsNullOrWhiteSpace($env:SystemDrive)) { "C:" } else { $env:SystemDrive }
  $publicRoot = Join-Path $systemDrive "Users\Public"
}
Remove-Shortcut (Join-Path $publicRoot "Desktop\Investment Lab.lnk")

$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Investment Lab"
Remove-Shortcut (Join-Path $startMenuDir "Investment Lab.lnk")
if ((Test-Path -LiteralPath $startMenuDir) -and -not $DryRun) {
  Remove-Item -LiteralPath $startMenuDir -Recurse -Force -ErrorAction SilentlyContinue
}

if (-not $KeepGeneratedData) {
  foreach ($path in @(
    "logs",
    "automation\reports",
    "automation\state",
    "automation\events",
    "automation\events_reports",
    "automation\events_state",
    "market_data\data",
    "market_data\reports",
    "market_data\state",
    "data\logs",
    "data\reports",
    "analysis_lab\data",
    "analysis_lab\reports",
    "electron-app\out",
    "electron-app\dist",
    "electron-app\release"
  )) {
    Remove-SafePath (Join-Path $repoRoot $path)
  }

  foreach ($dbFile in @("data\investment.db", "data\investment.db-shm", "data\investment.db-wal")) {
    Remove-SafePath (Join-Path $repoRoot $dbFile)
  }

  Get-ChildItem -Path $repoRoot -Recurse -Force -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    ForEach-Object { Remove-SafePath $_.FullName }
  Remove-SafePath (Join-Path $repoRoot ".pytest_cache")
}

if ($RemoveNodeModules) {
  Remove-SafePath (Join-Path $repoRoot "electron-app\node_modules")
}

if ($RemoveWorkspace) {
  if (-not $Yes) {
    throw "Refusing to remove the repository without -Yes. Re-run with -RemoveWorkspace -Yes if you really want to delete $repoRoot."
  }
  if ($DryRun) {
    Write-Step "Would remove workspace $repoRoot"
  } else {
    Set-Location $env:TEMP
    Remove-Item -LiteralPath $repoRoot -Recurse -Force
    Write-Output "[uninstall] Removed workspace $repoRoot"
  }
}

Write-Step "Uninstall complete."
