$ErrorActionPreference = "Stop"

$versions = Get-Content -Raw (Join-Path $PSScriptRoot "..\..\versions.json") | ConvertFrom-Json -AsHashtable
$version = $versions['clash-verge']
if (-not $version) {
    Write-Error "Missing 'clash-verge' version in src/versions.json"
    exit 1
}

$url = "https://github.com/clash-verge-rev/clash-verge-rev/releases/download/v$version/Clash.Verge_${version}_x64-setup.exe"
$installDir = Join-Path $env:ProgramFiles "Clash Verge"
$exePath = Join-Path $installDir "clash-verge.exe"

# Read installed version from the exe first, falling back to the uninstall registry
$current = $null
if (Test-Path $exePath) {
    try {
        $current = (Get-Item $exePath).VersionInfo.ProductVersion
    } catch {
        $current = $null
    }
}
if (-not $current) {
    $current = Get-ItemProperty "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*", "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -eq "Clash Verge" } |
        Select-Object -First 1 -ExpandProperty DisplayVersion
}

if ($current -and ($current -like "$version*")) {
    Write-Host "Clash Verge v$version already installed"
    exit 0
}

$installer = Join-Path $env:TEMP "Clash.Verge_${version}_x64-setup.exe"

function Invoke-Download {
    param([string]$Uri, [string]$OutFile)
    # curl.exe is bundled with Windows 10+ and handles retries/resume more reliably than Invoke-WebRequest
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (Test-Path $curl) {
        & $curl -sS -L --fail --retry 5 --retry-delay 3 --retry-all-errors -C - -o $OutFile $Uri
        if ($LASTEXITCODE -ne 0) {
            throw "curl download failed with exit code $LASTEXITCODE"
        }
        return
    }

    $params = @{ Uri = $Uri; OutFile = $OutFile; UseBasicParsing = $true }
    if ($env:HTTPS_PROXY) { $params.Proxy = $env:HTTPS_PROXY }
    Invoke-WebRequest @params
}

try {
    if (Test-Path $installer) { Remove-Item $installer -Force }
    Write-Host "Downloading Clash Verge v$version..."
    Invoke-Download -Uri $url -OutFile $installer

    # Stop the running app after download succeeds to avoid disrupting the user on download failure
    Get-Process -Name "clash-verge" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1

    Write-Host "Installing Clash Verge v$version..."
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator
    )
    $startParams = @{ FilePath = $installer; ArgumentList = "/S"; PassThru = $true; Wait = $true }
    # The per-machine NSIS installer needs elevation; prompt UAC when not running as admin
    if (-not $isAdmin) {
        Write-Host "Installing Clash Verge needs administrator privileges; a UAC popup will appear - click Yes to continue."
        $startParams.Verb = "RunAs"
    }
    $process = Start-Process @startParams
    if ($process.ExitCode -ne 0) {
        Write-Error "Clash Verge installer exited with code $($process.ExitCode)"
        exit $process.ExitCode
    }

    if (-not (Test-Path $exePath)) {
        Write-Error "Installation verification failed: $exePath not found"
        exit 1
    }

    $current = (Get-Item $exePath).VersionInfo.ProductVersion
    if (-not ($current -like "$version*")) {
        Write-Error "Installed version '$current' does not match expected '$version'"
        exit 1
    }

    Write-Host "Installed Clash Verge v$version"
    Write-Host "Next: open Clash Verge and import your subscription link manually (Profiles -> New -> paste URL -> Import)."
} finally {
    if (Test-Path $installer) { Remove-Item $installer -Force -ErrorAction SilentlyContinue }
}
