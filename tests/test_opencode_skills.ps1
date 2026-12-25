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
function skills {
    $script:calls += ,@($args)
    $global:LASTEXITCODE = $script:exitCode
}

. $setupPath
. $setupPath
if ($script:calls.Count -ne 2) { throw 'Rerun did not reapply skills.' }
foreach ($call in $script:calls) {
    if (($call -join '|') -ne 'add|mattpocock/skills|-a|opencode|-g|-y') {
        throw "Unexpected skills arguments: $call"
    }
}

$script:exitCode = 23
$failed = $false
try { . $setupPath } catch {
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
Write-Output 'PASS: OpenCode skills arguments, reruns, failure exit code and missing CLI'

