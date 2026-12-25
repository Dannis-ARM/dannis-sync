$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot '../src'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('config-status-' + [guid]::NewGuid())
$previousProfile = $env:USERPROFILE
$previousProxy = $env:SCOOP_PROXY
$state = @{ proxy = 'old' }
function scoop {
    $global:LASTEXITCODE = 0
    if ($args.Count -eq 2) { return $state.proxy }
    $state.proxy = $args[2]
}
try {
    $env:USERPROFILE = $fixture
    $env:SCOOP_PROXY = '127.0.0.1:7890'
    $claude = Join-Path $root 'agents/claude/install-cc-cfgs.ps1'
    $scoop = Join-Path $root 'tools/scoop/configure-scoop-proxy.ps1'
    foreach ($script in @($claude, $scoop)) {
        $output = & $script
        if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw "Missing changed status: $script" }
        $output = & $script
        if ($output -notcontains 'BOOTSTRAP_STATUS=already-configured') { throw "Missing unchanged status: $script" }
    }
    Write-Output 'PASS: Claude and Scoop report actual changed and unchanged configuration'
} finally {
    $env:USERPROFILE = $previousProfile
    $env:SCOOP_PROXY = $previousProxy
    Remove-Item Function:scoop
    if (Test-Path $fixture) { Remove-Item -LiteralPath $fixture -Recurse -Force }
}
