$ErrorActionPreference = "Stop"

$versions = Get-Content -Raw (Join-Path $PSScriptRoot "..\..\versions.json") | ConvertFrom-Json -AsHashtable
$version = $versions['opencode-cli']
if (-not $version) {
    Write-Error "Missing 'opencode-cli' version in src/versions.json"
    exit 1
}

# Fall back to the default bun shim path; PATH may be stale in the same bootstrap run
$bun = (Get-Command "bun" -ErrorAction SilentlyContinue).Source
if (-not $bun) { $bun = Join-Path $env:USERPROFILE ".bun\bin\bun.exe" }
if (-not (Test-Path $bun)) {
    Write-Error "bun not found; cannot install OpenCode CLI"
    exit 1
}

$opencode = (Get-Command "opencode" -ErrorAction SilentlyContinue).Source
if (-not $opencode) { $opencode = Join-Path $env:USERPROFILE ".bun\bin\opencode.exe" }

$current = $null
if (Test-Path $opencode) {
    try {
        $current = (& $opencode --version 2>$null | Out-String).Trim()
    } catch {
        $current = $null
    }
}

if ($current -and ($current -match [regex]::Escape($version))) {
    Write-Host "OpenCode CLI v$version already installed"
    exit 0
}

Write-Host "Installing OpenCode CLI v$version..."
& $bun install -g --trust "@opencode/cli@$version"
if ($LASTEXITCODE -ne 0) {
    Write-Error "bun install -g @opencode/cli@$version failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

if (-not (Test-Path $opencode)) {
    Write-Error "Installation verification failed: $opencode not found"
    exit 1
}

Write-Host "Installed OpenCode CLI v$version"
