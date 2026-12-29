$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$setup = Join-Path $PSScriptRoot '../src/agents/opencode/setup-opencode-config.ps1'
$source = (Resolve-Path (Join-Path $PSScriptRoot '../src/agents/opencode/configs/opencode.jsonc')).Path
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('opencode-config-' + [guid]::NewGuid())
$previousProfile = $env:USERPROFILE
try {
    $env:USERPROFILE = $fixture
    $configDir = Join-Path $fixture '.config/opencode'
    $target = Join-Path $configDir 'opencode.jsonc'
    $backupDir = Join-Path $configDir 'backups'

    # Fresh setup creates the symlink.
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Fresh link did not report configured' }
    $item = Get-Item -LiteralPath $target -Force
    if ($item.LinkType -ne 'SymbolicLink') { throw 'Fresh setup did not create a symlink' }
    if ((Get-Content -Raw -LiteralPath $target) -ne (Get-Content -Raw -LiteralPath $source)) { throw 'Linked config content mismatch' }

    # Rerun is a no-op and creates no backup.
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=already-configured') { throw 'Rerun did not report already-configured' }
    if (@(Get-ChildItem -Force -Path $backupDir -File -ErrorAction SilentlyContinue).Count -ne 0) { throw 'Rerun created unexpected backup' }

    # Existing regular file is backed up before being replaced.
    Remove-Item -LiteralPath $target -Force
    Set-Content -LiteralPath $target -Value '{"model":"old"}' -Encoding utf8
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Replacing existing config did not report configured' }
    $item = Get-Item -LiteralPath $target -Force
    if ($item.LinkType -ne 'SymbolicLink') { throw 'Existing config was not replaced by a symlink' }
    $backups = @(Get-ChildItem -Force -Path $backupDir -File)
    if ($backups.Count -ne 1) { throw "Expected 1 backup, found $($backups.Count)" }
    if ((Get-Content -Raw -LiteralPath $backups[0].FullName) -notmatch 'old') { throw 'Backup content mismatch' }

    # A symlink pointing elsewhere is repointed without a new backup.
    $other = Join-Path $fixture 'other.jsonc'
    Set-Content -LiteralPath $other -Value '{}' -Encoding utf8
    Remove-Item -LiteralPath $target -Force
    New-Item -ItemType SymbolicLink -Path $target -Target $other | Out-Null
    $output = & $setup
    if ($output -notcontains 'BOOTSTRAP_STATUS=configured') { throw 'Repointing symlink did not report configured' }
    $item = Get-Item -LiteralPath $target -Force
    $linked = @($item.Target)[0]
    if ([IO.Path]::GetFullPath($linked) -ne $source) { throw "Symlink points to unexpected target: $linked" }
    if (@(Get-ChildItem -Force -Path $backupDir -File).Count -ne 1) { throw 'Repointing symlink created unexpected backup' }

    Write-Output 'PASS: fresh link, idempotent rerun, backup replacement and symlink repoint'
} finally {
    $env:USERPROFILE = $previousProfile
    $link = Join-Path $fixture '.config/opencode/opencode.jsonc'
    if (Test-Path -LiteralPath $fixture) {
        try { if (Test-Path -LiteralPath $link) { [IO.File]::Delete($link) } } catch {}
        Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
    }
}
