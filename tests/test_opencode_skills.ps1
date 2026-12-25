$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$setupPath = Join-Path $PSScriptRoot '../src/agents/opencode/setup-opencode-skills.ps1'
$tokens = $null
$parseErrors = $null
$null = [System.Management.Automation.Language.Parser]::ParseFile(
    $setupPath, [ref]$tokens, [ref]$parseErrors
)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }

# Replace the external CLI so setup can be exercised without network or user changes.
$script:calls = @()
$script:exitCode = 0
$script:inventory = 'installed'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('opencode-skills-' + [guid]::NewGuid())
$null = New-Item -ItemType Directory -Path $fixture
Set-Content (Join-Path $fixture 'SKILL.md') '# Test skill'
function skills {
    $script:calls += ,@($args)
    $global:LASTEXITCODE = $script:exitCode
    if ($args[0] -eq 'list') {
        if ($script:inventory -eq 'empty') { return '[]' }
        @(@{ name = 'tdd'; source = 'mattpocock/skills'; agents = @('OpenCode'); path = $fixture; status = 'tracked' }) | ConvertTo-Json -AsArray
    }
}

. $setupPath
if (@($script:calls | Where-Object { $_[0] -eq 'add' }).Count) {
    throw 'Already installed skills triggered another remote installation.'
}
$script:calls = @()
. $setupPath -Force
if ($script:calls.Count -ne 1) { throw 'Forced install did not run exactly once.' }
foreach ($call in $script:calls) {
    if (($call -join '|') -ne 'add|mattpocock/skills|-a|opencode|-g|-y') {
        throw "Unexpected skills arguments: $call"
    }
}

$script:calls = @()
$script:inventory = 'empty'
. $setupPath
if (@($script:calls | Where-Object { $_[0] -eq 'add' }).Count -ne 1) {
    throw 'Fresh installation was skipped.'
}
$script:inventory = 'installed'
Remove-Item -LiteralPath (Join-Path $fixture 'SKILL.md')
$script:calls = @()
. $setupPath
if (@($script:calls | Where-Object { $_[0] -eq 'add' }).Count -ne 1) {
    throw 'Missing skill file was not repaired.'
}
Remove-Item -LiteralPath $fixture

$script:exitCode = 23
$failed = $false
try { . $setupPath -Force } catch {
    if ($_.Exception.Message -notmatch 'exit_code=23') { throw }
    $failed = $true
}
if (-not $failed) { throw 'CLI failure was not propagated.' }

function Get-Command { return $null }
$failed = $false
try { . $setupPath } catch {
    if ($_.Exception.Message -notmatch 'skills_cli_not_found') { throw }
    $failed = $true
} finally {
    Remove-Item Function:Get-Command
    Remove-Item Function:skills
}
if (-not $failed) { throw 'Missing CLI was not reported.' }
Write-Output 'PASS: local skip, forced install, fresh install, missing file, failure exit code and missing CLI'

