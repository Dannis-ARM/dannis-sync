<#
.SYNOPSIS
Registers the OpenCode background service to start at Windows logon.

.DESCRIPTION
Creates a Startup folder shortcut that runs `opencode service start` minimized.
Idempotent: an existing shortcut with the same target and arguments is kept.
#>
$ErrorActionPreference = "Stop"

# Fall back to the default bun shim path; PATH may be stale in the same bootstrap run
$opencode = (Get-Command "opencode" -ErrorAction SilentlyContinue).Source
if (-not $opencode) { $opencode = Join-Path $env:USERPROFILE ".bun\bin\opencode.exe" }
if (-not (Test-Path $opencode)) {
    Write-Error "opencode not found; cannot register autostart"
    exit 1
}

function Write-OpenCodeServiceHint {
    $serviceUrl = (& $opencode service status 2>$null | Out-String).Trim()
    if ($serviceUrl) { Write-Host "OpenCode service URL: $serviceUrl" }
    Write-Host "OpenCode Desktop: Settings -> Servers -> Add server"
}

$startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
$shortcutPath = Join-Path $startupDir "OpenCode Service.lnk"
$arguments = "service start"

$shell = New-Object -ComObject WScript.Shell
if (Test-Path $shortcutPath) {
    $existing = $shell.CreateShortcut($shortcutPath)
    if ($existing.TargetPath -eq $opencode -and $existing.Arguments -eq $arguments) {
        Write-Output 'BOOTSTRAP_STATUS=already-configured'
        Write-Host "OpenCode service autostart already configured: $shortcutPath"
        Write-OpenCodeServiceHint
        exit 0
    }
}

New-Item -ItemType Directory -Force -Path $startupDir | Out-Null
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $opencode
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = Split-Path -Parent $opencode
$shortcut.WindowStyle = 7
$shortcut.Description = "Start the OpenCode background service at logon"
$shortcut.Save()

Write-Host "Configured OpenCode service autostart: $shortcutPath"
Write-OpenCodeServiceHint

Write-Output 'BOOTSTRAP_STATUS=configured'
