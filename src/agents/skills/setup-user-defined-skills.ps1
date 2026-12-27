$ErrorActionPreference = 'Stop'
$changed = $false
$skills = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'user-defined') -Directory
foreach ($skill in $skills) {
    $source = Join-Path $skill.FullName 'SKILL.md'
    $hash = (Get-FileHash -LiteralPath $source).Hash
    foreach ($root in '.codex/skills', '.claude/skills', '.agents/skills') {
        $directory = Join-Path $env:USERPROFILE "$root/$($skill.Name)"
        $target = Join-Path $directory 'SKILL.md'
        if ((Test-Path -LiteralPath $target -PathType Leaf) -and
            (Get-FileHash -LiteralPath $target).Hash -eq $hash) {
            continue
        }
        $null = New-Item -ItemType Directory -Path $directory -Force
        Copy-Item -LiteralPath $source -Destination $target -Force
        Write-Host "event=user_skill_installed skill=$($skill.Name) root=$root"
        $changed = $true
    }
}
if ($changed) { Write-Output 'BOOTSTRAP_STATUS=configured' }
else { Write-Output 'BOOTSTRAP_STATUS=already-configured' }
