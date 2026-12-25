$ErrorActionPreference = "Stop"

# Fall back to the default bun shim path; PATH may be stale in the same bootstrap run
$opencode = (Get-Command "opencode" -ErrorAction SilentlyContinue).Source
if (-not $opencode) { $opencode = Join-Path $env:USERPROFILE ".bun\bin\opencode.exe" }
if (-not (Test-Path $opencode)) {
    Write-Error "opencode not found; cannot add opencode-websearch plugin"
    exit 1
}

# `opencode plugin add` is idempotent: it reports "already configured" and exits 0 on repeat runs
Write-Host "Adding opencode-websearch plugin..."
$output = & $opencode plugin add opencode-websearch
if ($LASTEXITCODE -ne 0) {
    Write-Error "opencode plugin add opencode-websearch failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Write-Host "opencode-websearch plugin configured"
$output | Write-Output
if (($output | Out-String) -match 'already configured') {
    Write-Output 'BOOTSTRAP_STATUS=already-configured'
} else {
    Write-Output 'BOOTSTRAP_STATUS=configured'
}
