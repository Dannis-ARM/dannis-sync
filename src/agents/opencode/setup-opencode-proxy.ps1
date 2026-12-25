<#
.SYNOPSIS
Persists proxy environment variables for the OpenCode background service.

.DESCRIPTION
The OpenCode background service does not inherit the bootstrap process
environment, so HTTP_PROXY/HTTPS_PROXY must be stored in its own service
configuration via `opencode service set env`. Idempotent: variables that
already hold the target value are skipped, and the service is only restarted
when something changed.

The proxy URL defaults to the HTTPS_PROXY/HTTP_PROXY injected by bootstrap.
#>
param(
    [string]$Proxy = $env:HTTPS_PROXY
)

$ErrorActionPreference = "Stop"

if (-not $Proxy) { $Proxy = $env:HTTP_PROXY }
if (-not $Proxy) {
    Write-Error "No proxy configured; set HTTPS_PROXY or HTTP_PROXY before running this script"
    exit 1
}

# Fall back to the default bun shim path; PATH may be stale in the same bootstrap run
$opencode = (Get-Command "opencode" -ErrorAction SilentlyContinue).Source
if (-not $opencode) { $opencode = Join-Path $env:USERPROFILE ".bun\bin\opencode.exe" }
if (-not (Test-Path $opencode)) {
    Write-Error "opencode not found; cannot configure OpenCode proxy"
    exit 1
}

$current = @{}
try {
    $raw = (& $opencode service get env 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -eq 0 -and $raw) {
        $parsed = $raw | ConvertFrom-Json
        foreach ($prop in $parsed.PSObject.Properties) {
            $current[$prop.Name] = $prop.Value
        }
    }
} catch {
    Write-Warning "Could not read current OpenCode service environment; applying proxy settings anyway"
}

$settings = [ordered]@{
    HTTP_PROXY  = $Proxy
    HTTPS_PROXY = $Proxy
}

$changed = @()
foreach ($name in $settings.Keys) {
    if ($current[$name] -eq $settings[$name]) {
        continue
    }
    & $opencode service set env $name $settings[$name] | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Error "opencode service set env $name failed with exit code $LASTEXITCODE"
        exit $LASTEXITCODE
    }
    $changed += $name
}

if ($changed.Count -eq 0) {
    Write-Output 'BOOTSTRAP_STATUS=already-configured'
    Write-Host "OpenCode proxy already configured: $($settings.HTTPS_PROXY)"
    exit 0
}

# Setting a managed variable stops the service; start it with the new environment
& $opencode service start
if ($LASTEXITCODE -ne 0) {
    Write-Error "opencode service start failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Write-Host "Configured OpenCode proxy ($($changed -join ', ')): $($settings.HTTPS_PROXY)"

Write-Output 'BOOTSTRAP_STATUS=configured'
