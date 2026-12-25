$ErrorActionPreference = 'Stop'

if (-not (Get-Command 'skills' -ErrorAction SilentlyContinue)) {
    throw 'event=opencode_skills_failed reason=skills_cli_not_found'
}

# Reapplying the same source updates the managed skills without creating duplicates.
Write-Host 'event=opencode_skills_install source=mattpocock/skills agent=opencode scope=global'
& skills add mattpocock/skills -a opencode -g -y
if ($LASTEXITCODE -ne 0) {
    throw "event=opencode_skills_failed exit_code=$LASTEXITCODE"
}
Write-Host 'event=opencode_skills_configured source=mattpocock/skills agent=opencode scope=global'
