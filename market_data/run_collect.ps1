$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

# Detect Python: prefer the runtime Python, fall back to system python, then python3
$runtimePython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$detected = @($runtimePython, "python", "python3") | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue } | Select-Object -First 1
if (-not $detected) {
  throw "Python not found. Install Python 3.10+ or ensure the Codex runtime is available."
}
& $detected (Join-Path $root "collect_market_data.py")

