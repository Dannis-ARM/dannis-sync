$ErrorActionPreference = "Stop"

<#
.SYNOPSIS
Installs Claude Code skills via `npx skills` (vercel-labs/skills).

.DESCRIPTION
Reads the pinned skills version from versions.json, checks whether all target
skills are already installed (via filesystem), and only runs `npx skills add`
when something is missing. Idempotent: re-running skips the slow git clone.
#>

# Read pinned version from versions.json (single source of truth)
$versions = Get-Content -Raw (Join-Path $PSScriptRoot "..\versions.json") | ConvertFrom-Json -AsHashtable
$version = $versions['skills']

# Target skills and their install location (~/.claude/skills/<name>)
$skillsDir = Join-Path $HOME ".claude\skills"
$targetSkills = @("tdd", "grill-with-docs", "handoff", "improve-codebase-architecture", "diagnose")

# Idempotent check: skip the slow `skills add` (git clone) if all are present
$missing = $targetSkills | Where-Object { -not (Test-Path (Join-Path $skillsDir $_)) }
if ($missing.Count -eq 0) {
    Write-Host "All target skills already installed, skipping."
    exit 0
}

Write-Host "Installing missing skills via npx skills@$version..." -ForegroundColor Cyan
$mattSkillsGithub = "https://github.com/mattpocock/skills"
npx --yes "skills@$version" add $mattSkillsGithub --skill ($missing -join " ") -g -a claude-code -y
