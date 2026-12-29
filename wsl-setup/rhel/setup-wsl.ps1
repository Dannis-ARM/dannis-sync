#Requires -Version 7.0
<#
.SYNOPSIS
Provisioning entrypoint for Rocky Linux 9 on WSL (idempotent).

.DESCRIPTION
1. Pre-check: Windows build supports mirrored networking, WSL is available, Clash listens on 127.0.0.1:7890
2. Merge %USERPROFILE%\.wslconfig (memory/swap/mirrored/sparseVhd); shutdown WSL if changed
3. Import Rocky 9 WSL image if missing
4. Set the Rocky 9 distro as the default WSL distro
5. Run rockylinux-init.py to converge the distro
#>
param(
    [string]$DistroName = "Rocky-9",
    [string]$User = "admin_dannis",
    [switch]$SkipWslConfig
)

$ErrorActionPreference = "Stop"
$scriptDir = $PSScriptRoot

function Assert-Preconditions {
    $build = [Environment]::OSVersion.Version.Build
    if ($build -lt 22621) {
        throw "Mirrored networking requires Windows 11 22H2+ (build >= 22621), current build is $build"
    }

    $wslVersion = & wsl --version 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "WSL is not available. Install or update WSL 2 first."
    }

    $listener = Get-NetTCPConnection -LocalPort 7890 -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalAddress -in @("127.0.0.1", "0.0.0.0", "::1", "::") } |
        Select-Object -First 1
    if (-not $listener) {
        throw "Clash is not listening on port 7890. Start Clash Verge, then re-run."
    }
}

function Resolve-Python {
    $cmd = Get-Command "python" -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw "Python not found on PATH; cannot run rockylinux-init.py"
    }
    return $cmd.Source
}

Write-Host "event=precheck_start"
Assert-Preconditions

if (-not $SkipWslConfig) {
    & (Join-Path $scriptDir "configure-wslconfig.ps1") -Shutdown
    if ($LASTEXITCODE -ne 0) { throw "configure-wslconfig.ps1 failed with exit code $LASTEXITCODE" }
}

& (Join-Path $scriptDir "install-rocklinux.ps1") -DistroName $DistroName
if ($LASTEXITCODE -ne 0) { throw "install-rocklinux.ps1 failed with exit code $LASTEXITCODE" }

Write-Host "event=wsl_set_default_start distro=$DistroName"
& wsl --set-default $DistroName
if ($LASTEXITCODE -ne 0) { throw "wsl --set-default $DistroName failed with exit code $LASTEXITCODE" }
Write-Host "event=wsl_set_default_complete distro=$DistroName"

$python = Resolve-Python
& $python (Join-Path $scriptDir "rockylinux-init.py") -d $DistroName -u $User
if ($LASTEXITCODE -ne 0) { throw "rockylinux-init.py failed with exit code $LASTEXITCODE" }

Write-Host "event=wsl_setup_complete distro=$DistroName user=$User"
