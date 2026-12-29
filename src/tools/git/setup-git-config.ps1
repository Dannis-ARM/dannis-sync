<#
.SYNOPSIS
Deploys the shared .gitconfig from this repository and registers it via include.path.

.DESCRIPTION
Copies configs/git-configs/.gitconfig to ~/.config/git-configs/.gitconfig and
ensures ~/.gitconfig contains exactly one include.path entry pointing at it
(~/.config/git-configs/.gitconfig). Existing ~/.gitconfig content is preserved;
the included shared config is read last and therefore overrides duplicate keys.
Idempotent: an up-to-date deployed file and include entry report already-configured.
#>
$ErrorActionPreference = "Stop"

$source = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..\..\..\configs\git-configs\.gitconfig")).Path
$includePath = "~/.config/git-configs/.gitconfig"
$configDir = Join-Path $env:USERPROFILE ".config\git-configs"
$target = Join-Path $configDir ".gitconfig"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "git not found on PATH; cannot configure globals"
}

$changed = $false

New-Item -ItemType Directory -Force -Path $configDir | Out-Null
$desiredBytes = [IO.File]::ReadAllBytes($source)
$currentBytes = if (Test-Path -LiteralPath $target) { [IO.File]::ReadAllBytes($target) } else { $null }
$sameFile = $currentBytes -and ($currentBytes.Length -eq $desiredBytes.Length) -and
    ([Convert]::ToBase64String($currentBytes) -eq [Convert]::ToBase64String($desiredBytes))
if (-not $sameFile) {
    [IO.File]::WriteAllBytes($target, $desiredBytes)
    $changed = $true
    Write-Host "Deployed shared Git config: $target"
}

$existing = @(& git config --global --get-all include.path 2>$null)
if ($LASTEXITCODE -ne 0) {
    $existing = @()
}
if (-not ($existing.Count -eq 1 -and $existing[0] -eq $includePath)) {
    # Pass the literal string: PowerShell expands a leading "~" in native-command
    # arguments that come from variables, which would bake in the current home path.
    & git config --global --replace-all include.path '~/.config/git-configs/.gitconfig'
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to set include.path in global Git config"
    }
    $changed = $true
    Write-Host "Registered include.path: $includePath"
}

if ($changed) {
    Write-Output 'BOOTSTRAP_STATUS=configured'
} else {
    Write-Host "Shared Git config already up to date: $target"
    Write-Output 'BOOTSTRAP_STATUS=already-configured'
}
