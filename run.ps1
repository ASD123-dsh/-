$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
  Write-Host "Creating virtual environment..."
  python -m venv .venv
  if ($LASTEXITCODE -ne 0) {
    throw "Failed to create virtual environment."
  }
}

Write-Host "Ensuring packaging tools..."
& $VenvPython -m pip install --timeout 15 wheel
if ($LASTEXITCODE -ne 0) {
  throw "Failed to install packaging tools."
}

Write-Host "Installing runtime dependencies..."
& $VenvPython -m pip install --timeout 15 -r requirements.txt
if ($LASTEXITCODE -ne 0) {
  throw "Failed to install runtime dependencies."
}

Write-Host "Starting File Encoding Switcher..."
& $VenvPython main.py
if ($LASTEXITCODE -ne 0) {
  throw "Application exited with an error."
}
