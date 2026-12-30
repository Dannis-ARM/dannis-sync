#Requires -Version 7.0
<#
.SYNOPSIS
Provisioning entrypoint for Rocky Linux 9 on WSL (idempotent).

.DESCRIPTION
1. Pre-check: Windows build supports mirrored networking, WSL is available, Clash listens on 127.0.0.1:7890
2. Merge %USERPROFILE%\.wslconfig (instanceIdleTimeout/memory/swap/mirrored/sparseVhd); shutdown WSL if changed
3. Import Rocky 9 WSL image if missing
4. Set the Rocky 9 distro as the default WSL distro
5. Run rockylinux-init.py to converge the distro

Bootstrap runs these phases as separate Tasks; this script composes them for
manual invocation.
#>
param(
    [string]$DistroName = "Rocky-9",
    [string]$User = "admin_dannis",
    [switch]$SkipWslConfig
)

$ErrorActionPreference = "Stop"
$scriptDir = $PSScriptRoot

Write-Host "event=precheck_start"
& (Join-Path $scriptDir "check-wsl-prereqs.ps1")
if ($LASTEXITCODE -ne 0) { throw "check-wsl-prereqs.ps1 failed with exit code $LASTEXITCODE" }

if (-not $SkipWslConfig) {
    & (Join-Path $scriptDir "setup-wslconfig.ps1")
    if ($LASTEXITCODE -ne 0) { throw "setup-wslconfig.ps1 failed with exit code $LASTEXITCODE" }
}

& (Join-Path $scriptDir "install-rocklinux.ps1") -DistroName $DistroName
if ($LASTEXITCODE -ne 0) { throw "install-rocklinux.ps1 failed with exit code $LASTEXITCODE" }

& (Join-Path $scriptDir "set-wsl-default.ps1") -DistroName $DistroName
if ($LASTEXITCODE -ne 0) { throw "set-wsl-default.ps1 failed with exit code $LASTEXITCODE" }

& (Join-Path $scriptDir "init-wsl.ps1") -DistroName $DistroName -User $User
if ($LASTEXITCODE -ne 0) { throw "init-wsl.ps1 failed with exit code $LASTEXITCODE" }

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { throw "Python not found on PATH; cannot run setup-wsl-opencode-autostart.py" }
& $pythonCmd.Source (Join-Path $scriptDir "setup-wsl-opencode-autostart.py") --distro-name $DistroName
if ($LASTEXITCODE -ne 0) { throw "setup-wsl-opencode-autostart.py failed with exit code $LASTEXITCODE" }

Write-Host "event=wsl_setup_complete distro=$DistroName user=$User"
