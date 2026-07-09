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

Write-Host "Installing build dependencies..."
& $VenvPython -m pip install --timeout 15 -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) {
  throw "Failed to install build dependencies."
}

Write-Host "Running tests..."
& $VenvPython -m pytest
if ($LASTEXITCODE -ne 0) {
  throw "Tests failed."
}

Write-Host "Building executable..."
& $VenvPython -m PyInstaller `
  --noconfirm `
  --clean `
  --onefile `
  --windowed `
  --add-data "vendor_tcl\tcl8.6;_tcl_data" `
  --add-data "vendor_tcl\tk8.6;_tk_data" `
  --name FileEncodingSwitcher `
  main.py
if ($LASTEXITCODE -ne 0) {
  throw "PyInstaller build failed."
}

Write-Host "Build complete: dist\FileEncodingSwitcher.exe"
