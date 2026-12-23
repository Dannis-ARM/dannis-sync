$ErrorActionPreference = "Stop"

# Check if already installed
if (Get-Command "claude" -ErrorAction SilentlyContinue) {
    Write-Host "Claude CLI already installed"
    claude --version
} else {
    # Install Claude CLI
    Write-Host "Installing Claude CLI..."
    irm -Proxy $env:HTTPS_PROXY https://claude.ai/install.ps1 | iex
}

# Install CC-Switch (handles its own precheck)
$scriptPath = Join-Path $PSScriptRoot "install-cc-switch.ps1"
& $scriptPath
