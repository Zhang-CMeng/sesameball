$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = ".desktop-env\Scripts\python.exe"
$env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot ".pibuild"
& $python make_icon.py
if ($LASTEXITCODE -ne 0) {throw "Icon failed"}
& $python -m PyInstaller --name Sesameball --windowed --onedir --icon icon.ico --add-data "engine.py;." --add-data "agent_flow.py;." --add-data "retrieval.py;." --add-data "mcp_client.py;." --add-data "icon.ico;." --noconfirm desktop.py
if ($LASTEXITCODE -ne 0) {throw "Build failed"}
