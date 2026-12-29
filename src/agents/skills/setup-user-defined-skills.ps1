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
function Add-DelegationRule {
    param(
        [Parameter(Mandatory = $true)][string]$AgentsPath,
        [Parameter(Mandatory = $true)][string]$FragmentPath
    )
    $exists = Test-Path -LiteralPath $AgentsPath -PathType Leaf
    if (-not $exists -or -not (Select-String -LiteralPath $AgentsPath -Pattern '^## External Agent Delegation\s*$' -Quiet)) {
        $rule = Get-Content -LiteralPath $FragmentPath -Raw
        $null = New-Item -ItemType Directory -Path (Split-Path $AgentsPath) -Force
        if ($exists) { $rule = "`n`n$rule" }
        Add-Content -LiteralPath $AgentsPath -Value $rule -NoNewline
        Write-Host "event=external_agent_delegation_configured file=$AgentsPath"
        $script:changed = $true
    }
}

Add-DelegationRule -AgentsPath (Join-Path $env:USERPROFILE '.codex/AGENTS.md') -FragmentPath (Join-Path $PSScriptRoot 'external-agent-delegation-codex.md')
Add-DelegationRule -AgentsPath (Join-Path $env:USERPROFILE '.config/opencode/AGENTS.md') -FragmentPath (Join-Path $PSScriptRoot 'external-agent-delegation-opencode.md')
if ($changed) { Write-Output 'BOOTSTRAP_STATUS=configured' }
else { Write-Output 'BOOTSTRAP_STATUS=already-configured' }
