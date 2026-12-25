$ErrorActionPreference = 'Stop'
$expected = $env:SCOOP_PROXY
if (-not $expected) { throw 'event=scoop_proxy_failed reason=missing_proxy' }
$current = (& scoop config proxy | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw "event=scoop_proxy_failed operation=read exit_code=$LASTEXITCODE" }
if ($current -eq $expected) {
    Write-Output 'BOOTSTRAP_STATUS=already-configured'
    exit 0
}
& scoop config proxy $expected
if ($LASTEXITCODE -ne 0) { throw "event=scoop_proxy_failed operation=write exit_code=$LASTEXITCODE" }
Write-Output 'BOOTSTRAP_STATUS=configured'
