$ErrorActionPreference = "Stop"

$url = "https://opencode.ai/update/api/latest/desktop/opencode/opencode-desktop-win-x64.exe"
$installDir = Join-Path $env:LOCALAPPDATA "Programs\ai.opencode.desktop"
$exePath = Join-Path $installDir "opencode-desktop.exe"

if (Test-Path $exePath) {
    Write-Host "OpenCode Desktop already installed at $installDir"
    exit 0
}

$installer = Join-Path $env:TEMP "opencode-desktop-setup.exe"

try {
    Write-Host "Downloading OpenCode Desktop..."
    $params = @{ Uri = $url; OutFile = $installer; UseBasicParsing = $true }
    if ($env:HTTPS_PROXY) { $params.Proxy = $env:HTTPS_PROXY }
    Invoke-WebRequest @params

    Get-Process -Name "opencode-desktop" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1

    Write-Host "Installing OpenCode Desktop..."
    $process = Start-Process -FilePath $installer -ArgumentList "/S" -PassThru -Wait
    if ($process.ExitCode -ne 0) {
        Write-Error "OpenCode Desktop installer exited with code $($process.ExitCode)"
        exit $process.ExitCode
    }

    if (-not (Test-Path $exePath)) {
        Write-Error "Installation verification failed: $exePath not found"
        exit 1
    }

    Write-Host "Installed OpenCode Desktop"
} finally {
    if (Test-Path $installer) { Remove-Item $installer -Force -ErrorAction SilentlyContinue }
}
