#Requires -Version 7.0
<#
.SYNOPSIS
Checks WSL provisioning prerequisites: Windows 11 22H2+, WSL available, Clash on 7890.
#>
$ErrorActionPreference = "Stop"

$build = [Environment]::OSVersion.Version.Build
if ($build -lt 22621) {
    throw "Mirrored networking requires Windows 11 22H2+ (build >= 22621), current build is $build"
}

& wsl --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "WSL is not available. Install or update WSL 2 first."
}

$listener = Get-NetTCPConnection -LocalPort 7890 -State Listen -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalAddress -in @("127.0.0.1", "0.0.0.0", "::1", "::") } |
    Select-Object -First 1
if (-not $listener) {
    throw "Clash is not listening on port 7890. Start Clash Verge, then re-run."
}

Write-Host "event=precheck_ok build=$build"
