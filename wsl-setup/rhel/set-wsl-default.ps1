#Requires -Version 7.0
<#
.SYNOPSIS
Sets the default WSL distro.
#>
param(
    [string]$DistroName = "Rocky-9"
)

$ErrorActionPreference = "Stop"

Write-Host "event=wsl_set_default_start distro=$DistroName"
& wsl --set-default $DistroName
if ($LASTEXITCODE -ne 0) {
    throw "wsl --set-default $DistroName failed with exit code $LASTEXITCODE"
}
Write-Host "event=wsl_set_default_complete distro=$DistroName"
