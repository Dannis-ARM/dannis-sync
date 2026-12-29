#Requires -Version 7.0
<#
.SYNOPSIS
Applies %USERPROFILE%\.wslconfig settings and shuts down WSL only when changed.
#>
$ErrorActionPreference = "Stop"

& (Join-Path $PSScriptRoot "configure-wslconfig.ps1") -Shutdown
if ($LASTEXITCODE -ne 0) {
    throw "configure-wslconfig.ps1 failed with exit code $LASTEXITCODE"
}
