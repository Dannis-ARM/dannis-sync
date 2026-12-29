$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$setup = Join-Path $PSScriptRoot '../src/tools/git/setup-git-config.ps1'
$source = (Resolve-Path (Join-Path $PSScriptRoot '../configs/git-configs/.gitconfig')).Path
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('git-config-' + [guid]::NewGuid())
$previousProfile = $env:USERPROFILE
$previousHome = $env:HOME
try {
    New-Item -ItemType Directory -Force -Path $fixture | Out-Null
    $env:USERPROFILE = $fixture
    $env:HOME = $fixture
    $target = Join-Path $fixture '.config/git-configs/.gitconfig'
    $includePath = '~/.config/git-configs/.gitconfig'

    # Fresh setup deploys file and include.path.
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Fresh setup did not report configured' }
    if ((Get-Content -Raw -LiteralPath $target) -ne (Get-Content -Raw -LiteralPath $source)) { throw 'Deployed config content mismatch' }
    $includes = @(& git config --global --get-all include.path)
    if ($includes.Count -ne 1 -or $includes[0] -ne $includePath) { throw 'include.path not registered exactly once' }
    $name = (& git config --global --includes --get user.name).Trim()
    if ($name -ne 'Dannis') { throw "Effective user.name mismatch: $name" }

    # Rerun is a no-op.
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=already-configured') { throw 'Rerun did not report already-configured' }

    # Stale deployed file is refreshed.
    Set-Content -LiteralPath $target -Value '# stale' -Encoding utf8
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Stale file did not report configured' }
    if ((Get-Content -Raw -LiteralPath $target) -ne (Get-Content -Raw -LiteralPath $source)) { throw 'Stale config was not refreshed' }

    # Duplicate include entries are collapsed to a single entry.
    & git config --global --add include.path '~/other.gitconfig'
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Duplicate include did not report configured' }
    $includes = @(& git config --global --get-all include.path)
    if ($includes.Count -ne 1 -or $includes[0] -ne $includePath) { throw 'Duplicate include entries were not collapsed' }

    Write-Output 'PASS: fresh deploy, idempotent rerun, stale refresh and include collapse'
} finally {
    $env:USERPROFILE = $previousProfile
    $env:HOME = $previousHome
    if (Test-Path -LiteralPath $fixture) { Remove-Item -LiteralPath $fixture -Recurse -Force }
}
