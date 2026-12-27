$ErrorActionPreference = 'Stop'
$changed = $false
$skills = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'user-defined') -Directory
foreach ($skill in $skills) {
    $null = Get-Item -LiteralPath (Join-Path $skill.FullName 'SKILL.md')
    foreach ($file in Get-ChildItem -LiteralPath $skill.FullName -File -Recurse) {
        $relative = [IO.Path]::GetRelativePath($skill.FullName, $file.FullName)
        $hash = (Get-FileHash -LiteralPath $file.FullName).Hash
        foreach ($root in '.codex/skills', '.claude/skills', '.agents/skills') {
            $target = Join-Path $env:USERPROFILE "$root/$($skill.Name)/$relative"
            if ((Test-Path -LiteralPath $target -PathType Leaf) -and
                (Get-FileHash -LiteralPath $target).Hash -eq $hash) {
                continue
            }
            $null = New-Item -ItemType Directory -Path (Split-Path $target) -Force
            Copy-Item -LiteralPath $file.FullName -Destination $target -Force
            Write-Host "event=user_skill_installed skill=$($skill.Name) root=$root file=$relative"
            $changed = $true
        }
    }
}
$agents = Join-Path $env:USERPROFILE '.codex/AGENTS.md'
$exists = Test-Path -LiteralPath $agents -PathType Leaf
if (-not $exists -or -not (Select-String -LiteralPath $agents -Pattern '^## External Agent Delegation\s*$' -Quiet)) {
    $rule = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'external-agent-delegation.md') -Raw
    $null = New-Item -ItemType Directory -Path (Split-Path $agents) -Force
    if ($exists) { $rule = "`n`n$rule" }
    Add-Content -LiteralPath $agents -Value $rule -NoNewline
    Write-Host 'event=external_agent_delegation_configured'
    $changed = $true
}
if ($changed) { Write-Output 'BOOTSTRAP_STATUS=configured' }
else { Write-Output 'BOOTSTRAP_STATUS=already-configured' }
