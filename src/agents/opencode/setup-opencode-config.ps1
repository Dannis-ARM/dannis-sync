<#
.SYNOPSIS
Links the global OpenCode configuration to this repository.

.DESCRIPTION
Creates a symbolic link from ~/.config/opencode/opencode.jsonc to
src/agents/opencode/configs/opencode.jsonc. Existing regular files are backed
up under ~/.config/opencode/backups before being replaced. Machine-specific
files (service.json, auth.json) are intentionally left untouched.
Idempotent: an existing correct symlink is reported as already configured.
#>
$ErrorActionPreference = "Stop"

$source = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "configs\opencode.jsonc")).Path
$configDir = Join-Path $env:USERPROFILE ".config\opencode"
$target = Join-Path $configDir "opencode.jsonc"
$backupDir = Join-Path $configDir "backups"

$item = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue

if ($item -and $item.LinkType -eq "SymbolicLink") {
    $linkTarget = @($item.Target)[0]
    if ($linkTarget) {
        $resolved = if ([IO.Path]::IsPathRooted($linkTarget)) { $linkTarget } else { Join-Path $configDir $linkTarget }
        if ([IO.Path]::GetFullPath($resolved) -ieq $source) {
            Write-Output 'BOOTSTRAP_STATUS=already-configured'
            Write-Host "OpenCode config already linked: $target -> $source"
            exit 0
        }
    }
}

if ($item) {
    if ($item.PSIsContainer) {
        throw "OpenCode config target is a directory: $target"
    }
    if ($item.LinkType -ne "SymbolicLink") {
        New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $backupPath = Join-Path $backupDir ("opencode_{0}{1}" -f $stamp, [IO.Path]::GetExtension($target))
        Copy-Item -LiteralPath $target -Destination $backupPath -Force
        Write-Host "Backed up existing OpenCode config: $target -> $backupPath"
    }
    Remove-Item -LiteralPath $target -Force
}

New-Item -ItemType Directory -Force -Path $configDir | Out-Null
try {
    New-Item -ItemType SymbolicLink -Path $target -Target $source -ErrorAction Stop | Out-Null
} catch {
    throw "Failed to create OpenCode config symlink $target -> $source (enable Developer Mode or run elevated): $($_.Exception.Message)"
}

Write-Host "Configured OpenCode config symlink: $target -> $source"
Write-Output 'BOOTSTRAP_STATUS=configured'
