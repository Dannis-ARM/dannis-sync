# Optional: install usbipd-win on Windows so an iPad can be attached to WSL.
# Only needed for direct USB deploy from WSL (xtool devices/install/run), NOT for building an IPA.
# Run as Administrator. Idempotent: safe to re-run.

$ErrorActionPreference = 'Stop'

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  throw 'Please run this script from an elevated (Administrator) PowerShell.'
}

$existing = Get-Command usbipd -ErrorAction SilentlyContinue
if (-not $existing) {
  $fallback = Join-Path $env:ProgramFiles 'usbipd-win\usbipd.exe'
  if (Test-Path $fallback) {
    $env:Path = "$env:Path;$env:ProgramFiles\usbipd-win"
    $existing = Get-Command usbipd -ErrorAction SilentlyContinue
  }
}

if ($existing) {
  Write-Host "usbipd already installed: $($existing.Source)"
} else {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw 'winget not found. Install usbipd-win manually from https://github.com/dorssel/usbipd-win/releases'
  }
  Write-Host 'Installing usbipd-win via winget...'
  winget install --exact --id dorssel.usbipd-win --accept-source-agreements --accept-package-agreements
  $env:Path = "$env:Path;$env:ProgramFiles\usbipd-win"
  $existing = Get-Command usbipd -ErrorAction SilentlyContinue
  if (-not $existing) {
    throw 'usbipd installed but not found in this session. Reopen PowerShell and run attach-ipad.ps1.'
  }
}

& usbipd --version
Write-Host ''
Write-Host 'Done. Next: connect the iPad, tap "Trust This Computer", then run:'
Write-Host '  .\src\wsl\ios-setup\windows\attach-ipad.ps1'
