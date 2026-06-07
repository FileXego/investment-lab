param(
  [switch]$SkipBuild = $false,
  [switch]$InstallScheduledTasks = $false
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent $scriptDir
$electronRoot = Join-Path $repoRoot "electron-app"
$launcher = Join-Path $electronRoot "launch.ps1"

function Ensure-File {
  param([string]$Path)
  if (-not (Test-Path $Path)) {
    throw "Required file not found: $Path"
  }
}

function New-Shortcut {
  param([string]$Path)
  $shell = New-Object -ComObject WScript.Shell
  $shortcut = $shell.CreateShortcut($Path)
  $shortcut.TargetPath = "powershell.exe"
  $shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$launcher`""
  $shortcut.WorkingDirectory = $electronRoot
  $icon = Join-Path $electronRoot "resources\icon.ico"
  if (Test-Path $icon) {
    $shortcut.IconLocation = $icon
  }
  $shortcut.Description = "Investment Lab"
  $shortcut.Save()
}

Ensure-File $launcher
Ensure-File (Join-Path $electronRoot "package.json")

if (-not $SkipBuild) {
  Push-Location $electronRoot
  try {
    if (-not (Test-Path "node_modules")) {
      npm ci
    }
    npm run build
  } finally {
    Pop-Location
  }
}

$desktop = [Environment]::GetFolderPath("DesktopDirectory")
New-Shortcut (Join-Path $desktop "Investment Lab.lnk")

$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Investment Lab"
New-Item -ItemType Directory -Path $startMenuDir -Force | Out-Null
New-Shortcut (Join-Path $startMenuDir "Investment Lab.lnk")

if ($InstallScheduledTasks) {
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repoRoot "market_data\install_daily_collection.ps1")
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repoRoot "automation\install_daily_task.ps1")
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repoRoot "automation\install_daily_events.ps1")
}

Write-Output "Investment Lab installed."
Write-Output "Desktop shortcut: $(Join-Path $desktop 'Investment Lab.lnk')"
Write-Output "Start Menu shortcut: $(Join-Path $startMenuDir 'Investment Lab.lnk')"
