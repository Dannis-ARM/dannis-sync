#Requires -Version 7.0
<#
.SYNOPSIS
Idempotently merges WSL 2 resource/network settings into %USERPROFILE%\.wslconfig.

.DESCRIPTION
- [general] instanceIdleTimeout=-1 (disable WSL distro auto shutdown)
- memory = physical RAM x 50% (rounded up to whole GB)
- swap   = memory x 25% (rounded up to whole GB)
- networkingMode=mirrored, autoProxy=true, autoMemoryReclaim=gradual, sparseVhd=true
Unknown sections and keys are preserved. A timestamped backup is written before changes.
#>
param(
    [string]$Path = (Join-Path $env:USERPROFILE ".wslconfig"),
    [switch]$Shutdown
)

$ErrorActionPreference = "Stop"

function Get-WslMemorySettings {
    $totalBytes = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
    $totalGB = $totalBytes / 1GB
    $memoryGB = [int][math]::Max(2, [math]::Ceiling($totalGB / 2))
    $swapGB = [int][math]::Max(1, [math]::Ceiling($memoryGB / 4))
    return @{ MemoryGB = $memoryGB; SwapGB = $swapGB }
}

function Merge-IniContent {
    param(
        [string]$Content,
        [System.Collections.Specialized.OrderedDictionary]$Desired
    )

    # Parse into sections preserving unknown keys and comments
    $sections = [System.Collections.Generic.List[object]]::new()
    $current = $null
    foreach ($rawLine in ($Content -split "`r?`n")) {
        $line = $rawLine.Trim()
        if ($line -match '^\[(.+)\]$') {
            $current = [pscustomobject]@{
                Name    = $Matches[1].Trim()
                Entries = [System.Collections.Generic.List[string]]::new()
            }
            $sections.Add($current)
        } elseif ($line -ne "" -and $null -ne $current) {
            $current.Entries.Add($line)
        }
    }

    foreach ($sectionName in $Desired.Keys) {
        $section = $sections | Where-Object { $_.Name -ieq $sectionName } | Select-Object -First 1
        if (-not $section) {
            $section = [pscustomobject]@{
                Name    = $sectionName
                Entries = [System.Collections.Generic.List[string]]::new()
            }
            $sections.Add($section)
        }
        foreach ($key in $Desired[$sectionName].Keys) {
            $entry = "$key=$($Desired[$sectionName][$key])"
            $index = -1
            for ($i = 0; $i -lt $section.Entries.Count; $i++) {
                if ($section.Entries[$i] -match "^\s*$([regex]::Escape($key))\s*=") {
                    $index = $i
                    break
                }
            }
            if ($index -ge 0) {
                $section.Entries[$index] = $entry
            } else {
                $section.Entries.Add($entry)
            }
        }
    }

    $blocks = foreach ($section in $sections) {
        (@("[$($section.Name)]") + $section.Entries) -join "`n"
    }
    return ($blocks -join "`n`n") + "`n"
}

$mem = Get-WslMemorySettings
$desired = [ordered]@{
    "general"      = [ordered]@{
        instanceIdleTimeout = "-1"
    }
    "wsl2"         = [ordered]@{
        memory         = "$($mem.MemoryGB)GB"
        swap           = "$($mem.SwapGB)GB"
        networkingMode = "mirrored"
        autoProxy      = "true"
    }
    "experimental" = [ordered]@{
        autoMemoryReclaim = "gradual"
        sparseVhd         = "true"
    }
}

$existing = if (Test-Path -LiteralPath $Path) { Get-Content -LiteralPath $Path -Raw } else { "" }
$merged = Merge-IniContent -Content $existing -Desired $desired

if ($merged.Trim() -eq $existing.Trim()) {
    Write-Host "event=wslconfig_unchanged path=$Path memory=$($mem.MemoryGB)GB swap=$($mem.SwapGB)GB"
    Write-Output "WSL_CONFIG_CHANGED=false"
    exit 0
}

if (Test-Path -LiteralPath $Path) {
    $backup = "$Path.bak.$(Get-Date -Format 'yyyyMMddHHmmss')"
    Copy-Item -LiteralPath $Path -Destination $backup -Force
    Write-Host "event=wslconfig_backup path=$backup"
}

$parent = Split-Path -Parent $Path
if ($parent -and -not (Test-Path -LiteralPath $parent)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
}
Set-Content -LiteralPath $Path -Value $merged -NoNewline -Encoding utf8
Write-Host "event=wslconfig_updated path=$Path memory=$($mem.MemoryGB)GB swap=$($mem.SwapGB)GB"
Write-Output "WSL_CONFIG_CHANGED=true"

if ($Shutdown) {
    Write-Host "event=wsl_shutdown"
    & wsl --shutdown
    if ($LASTEXITCODE -ne 0) {
        Write-Error "wsl --shutdown failed with exit code $LASTEXITCODE"
        exit $LASTEXITCODE
    }
}
