#Requires -Version 7.0
<#
.SYNOPSIS
Converges an existing Rocky 9 WSL distro via rockylinux-init.py.
#>
param(
    [string]$DistroName = "Rocky-9",
    [string]$User = "admin_dannis"
)

$ErrorActionPreference = "Stop"

$pythonCmd = Get-Command "python" -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    throw "Python not found on PATH; cannot run rockylinux-init.py"
}

& $pythonCmd.Source (Join-Path $PSScriptRoot "rockylinux-init.py") -d $DistroName -u $User
if ($LASTEXITCODE -ne 0) {
    throw "rockylinux-init.py failed with exit code $LASTEXITCODE"
}
