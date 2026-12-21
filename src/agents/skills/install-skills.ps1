$ErrorActionPreference = "Stop"

$versions = Get-Content -Raw (Join-Path $PSScriptRoot "..\..\versions.json") | ConvertFrom-Json -AsHashtable
$version = $versions['skills']
if (-not $version) {
    Write-Error "Missing 'skills' version in src/versions.json"
    exit 1
}

if (-not (Get-Command "npm" -ErrorAction SilentlyContinue)) {
    Write-Error "npm not found; Node.js is required to install skills"
    exit 1
}

$current = $null
if (Get-Command "skills" -ErrorAction SilentlyContinue) {
    try {
        $current = (& skills --version 2>$null | Out-String).Trim()
    } catch {
        $current = $null
    }
}

if ($current -and ($current -match [regex]::Escape($version))) {
    Write-Host "skills v$version already installed"
    exit 0
}

Write-Host "Installing skills v$version..."
npm install -g "skills@$version"
if ($LASTEXITCODE -ne 0) {
    Write-Error "npm install -g skills@$version failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}
Write-Host "Installed skills v$version"
