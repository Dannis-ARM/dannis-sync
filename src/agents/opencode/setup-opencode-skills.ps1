param([switch]$Force)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command 'skills' -ErrorAction SilentlyContinue)) {
    throw 'event=opencode_skills_failed reason=skills_cli_not_found'
}

if (-not $Force) {
    $raw = & skills list -g -a opencode --json
    if ($LASTEXITCODE -ne 0) {
        throw "event=opencode_skills_failed operation=list exit_code=$LASTEXITCODE"
    }
    $installed = @($raw | ConvertFrom-Json | Where-Object { $_.source -eq 'mattpocock/skills' -and $_.path })
    $incomplete = @($installed | Where-Object {
        $_.status -ne 'tracked' -or $_.agents -notcontains 'OpenCode' -or
        -not (Test-Path -LiteralPath (Join-Path $_.path 'SKILL.md') -PathType Leaf)
    })
    if ($installed.Count -gt 0 -and $incomplete.Count -eq 0) {
        Write-Output 'BOOTSTRAP_STATUS=already-configured'
        Write-Host 'event=opencode_skills_skipped reason=already_installed source=mattpocock/skills'
        return
    }
}

Write-Host 'event=opencode_skills_install source=mattpocock/skills agent=opencode scope=global'
& skills add mattpocock/skills -a opencode -g -y
if ($LASTEXITCODE -ne 0) {
    throw "event=opencode_skills_failed exit_code=$LASTEXITCODE"
}
Write-Host 'event=opencode_skills_configured source=mattpocock/skills agent=opencode scope=global'

Write-Output 'BOOTSTRAP_STATUS=configured'
