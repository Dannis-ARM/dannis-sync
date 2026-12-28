$ErrorActionPreference = "Stop"

# Fall back to the default bun shim path; PATH may be stale in the same bootstrap run
$opencode = (Get-Command "opencode" -ErrorAction SilentlyContinue).Source
if (-not $opencode) { $opencode = Join-Path $env:USERPROFILE ".bun\bin\opencode.exe" }
if (-not (Test-Path $opencode)) {
    Write-Error "opencode not found; cannot add plugins"
    exit 1
}

$plugins = @("opencode-websearch", "opencode-mobile-notifications@0.1.2")
$status = "already-configured"

foreach ($plugin in $plugins) {
    Write-Host "Adding $plugin plugin..."
    $output = & $opencode plugin add $plugin
    if ($LASTEXITCODE -ne 0) {
        Write-Error "opencode plugin add $plugin failed with exit code $LASTEXITCODE"
        exit $LASTEXITCODE
    }
    Write-Host "$plugin plugin configured"
    $output | Write-Output
    if (-not (($output | Out-String) -match 'already configured')) {
        $status = "configured"
    }
}

Write-Output "BOOTSTRAP_STATUS=$status"
