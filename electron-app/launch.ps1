# Investment Lab launcher
# Opens the Electron app from the local build. Optional data collection runs in
# the background so the desktop shortcut does not appear to do nothing.
param(
  [switch]$ForceCollect = $false,
  [switch]$SkipCollect = $false
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$projRoot = Split-Path -Parent $root
$logDir = Join-Path $projRoot "logs"
$logFile = Join-Path $logDir "launch.log"
$today = (Get-Date).ToString("yyyy-MM-dd")

New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Write-Log {
  param([string]$Message)
  "[$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))] $Message" | Add-Content -Path $logFile -Encoding UTF8
}

function Find-Python {
  $runtimePy = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
  foreach ($candidate in @($runtimePy, "python", "py", "python3")) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
  }
  return $null
}

function Test-NeedsCollection {
  param([string]$StateFile)
  if ($ForceCollect) { return $true }
  if (-not (Test-Path $StateFile)) { return $true }
  try {
    $json = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $lastDate = if ($json.last_run) { $json.last_run.Substring(0, 10) } else { "" }
    return $lastDate -ne $today
  } catch {
    return $true
  }
}

function Start-BackgroundPython {
  param([string]$PythonExe, [string]$ScriptPath, [string]$Label)
  if (-not (Test-Path $ScriptPath)) {
    Write-Log "$Label skipped; script missing: $ScriptPath"
    return
  }
  Write-Log "$Label started in background"
  Start-Process `
    -FilePath $PythonExe `
    -ArgumentList @($ScriptPath) `
    -WorkingDirectory $projRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logDir "$Label.out.log") `
    -RedirectStandardError (Join-Path $logDir "$Label.err.log") | Out-Null
}

try {
  $electronExe = Join-Path $root "node_modules\electron\dist\electron.exe"
  $mainEntry = Join-Path $root "out\main\index.js"
  $rendererEntry = Join-Path $root "out\renderer\index.html"

  if (-not (Test-Path $electronExe)) {
    throw "Electron executable not found: $electronExe"
  }
  if (-not (Test-Path $mainEntry) -or -not (Test-Path $rendererEntry)) {
    Write-Log "Build output missing; running npm run build"
    $npm = Get-Command "npm" -ErrorAction SilentlyContinue
    if (-not $npm) { throw "npm not found and build output is missing" }
    $build = Start-Process `
      -FilePath $npm.Source `
      -ArgumentList @("run", "build") `
      -WorkingDirectory $root `
      -WindowStyle Hidden `
      -PassThru `
      -RedirectStandardOutput (Join-Path $logDir "build.out.log") `
      -RedirectStandardError (Join-Path $logDir "build.err.log")
    $build.WaitForExit()
    if ($build.ExitCode -ne 0) { throw "npm run build failed; see logs\build.err.log" }
  }

  Write-Log "Starting Investment Lab"
  Start-Process -FilePath $electronExe -ArgumentList @(".") -WorkingDirectory $root | Out-Null

  if (-not $SkipCollect) {
    $python = Find-Python
    if ($python) {
      $mktState = Join-Path $projRoot "market_data\state\last_run.json"
      $intelState = Join-Path $projRoot "automation\state\last_run.json"
      $eventsState = Join-Path $projRoot "automation\events_state\last_run.json"
      if (Test-NeedsCollection $mktState) {
        Start-BackgroundPython $python (Join-Path $projRoot "market_data\collect_market_data.py") "market_data"
      }
      if (Test-NeedsCollection $intelState) {
        Start-BackgroundPython $python (Join-Path $projRoot "automation\investment_intel.py") "investment_intel"
      }
      if (Test-NeedsCollection $eventsState) {
        Start-BackgroundPython $python (Join-Path $projRoot "automation\collect_events.py") "collect_events"
      }
    } else {
      Write-Log "Python not found; background collection skipped"
    }
  }
} catch {
  Write-Log "ERROR: $($_.Exception.Message)"
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show(
    "Investment Lab 启动失败。请查看日志：$logFile`n`n$($_.Exception.Message)",
    "Investment Lab",
    "OK",
    "Error"
  ) | Out-Null
  exit 1
}
