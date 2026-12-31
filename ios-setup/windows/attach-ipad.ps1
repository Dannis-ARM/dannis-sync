# Optional: bind/attach a USB-connected iPad to WSL via usbipd-win.
# Only needed for direct USB deploy from WSL; NOT needed to build an IPA.
# Run as Administrator (usbipd bind requires elevation).
#
# Usage:
#   .\attach-ipad.ps1
#   .\attach-ipad.ps1 -BusId 2-3
#   .\attach-ipad.ps1 -WslDistro Rocky-9 -AutoAttach

param(
  [string]$BusId = '',
  [string]$WslDistro = '',
  [switch]$AutoAttach
)

$ErrorActionPreference = 'Stop'

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  throw 'Please run this script from an elevated (Administrator) PowerShell.'
}

$usbipd = Get-Command usbipd -ErrorAction SilentlyContinue
if (-not $usbipd) {
  $fallback = Join-Path $env:ProgramFiles 'usbipd-win\usbipd.exe'
  if (Test-Path $fallback) {
    $env:Path = "$env:Path;$env:ProgramFiles\usbipd-win"
    $usbipd = Get-Command usbipd -ErrorAction SilentlyContinue
  }
}
if (-not $usbipd) {
  throw 'usbipd not found. Run install-usbipd.ps1 first (or reopen PowerShell after installing).'
}

$lines = & usbipd list
if ($LASTEXITCODE -ne 0) {
  throw 'usbipd list failed.'
}

if (-not $BusId) {
  $candidates = @()
  foreach ($line in $lines) {
    if ($line -match '^\s*(\d+-\d+)\s+\S+\s+.*Apple.*$') {
      $candidates += [pscustomobject]@{
        BusId = $Matches[1]
        Line  = $line.Trim()
      }
    }
  }
  if ($candidates.Count -eq 0) {
    Write-Host $lines
    throw 'No Apple USB device found. Connect the iPad with a data cable, unlock it, and tap "Trust This Computer".'
  }
  if ($candidates.Count -gt 1) {
    Write-Host 'Multiple Apple devices found; pass -BusId explicitly:'
    $candidates | ForEach-Object { Write-Host "  $($_.BusId)  $($_.Line)" }
    exit 1
  }
  $BusId = $candidates[0].BusId
  Write-Host "Found Apple device at BUSID $BusId"
}

$stateLine = $lines | Where-Object { $_ -match "^\s*$([regex]::Escape($BusId))\s+" } | Select-Object -First 1
if (-not $stateLine) {
  Write-Host $lines
  throw "BUSID $BusId not found in usbipd list."
}
Write-Host "Device: $($stateLine.Trim())"

if ($stateLine -match 'Not shared') {
  Write-Host "Binding BUSID $BusId (persists across reboots)..."
  & usbipd bind --busid $BusId
  if ($LASTEXITCODE -ne 0) { throw "usbipd bind --busid $BusId failed." }
} else {
  Write-Host 'Already bound (Shared/Attached).'
}

if ($stateLine -match 'Attached') {
  Write-Host 'Device is already attached; detaching and re-attaching to refresh the WSL connection...'
  & usbipd detach --busid $BusId
}

$attachArgs = @('attach', '--busid', $BusId)
if ($WslDistro) {
  $attachArgs += @('--wsl', $WslDistro)
} else {
  $attachArgs += '--wsl'
}
if ($AutoAttach) {
  $attachArgs += '--auto-attach'
}

Write-Host "Attaching BUSID $BusId to WSL..."
& usbipd @attachArgs
if ($LASTEXITCODE -ne 0) { throw "usbipd attach failed for BUSID $BusId." }

Write-Host ''
Write-Host 'Done. In WSL verify with:'
Write-Host '  idevice_id -l'
Write-Host '  xtool devices'
