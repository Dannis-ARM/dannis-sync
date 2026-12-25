$ErrorActionPreference = "Stop"

$port = 7890
$configDir = Join-Path $env:APPDATA "io.github.clash-verge-rev.clash-verge-rev"
$vergeYaml = Join-Path $configDir "verge.yaml"
$configYaml = Join-Path $configDir "config.yaml"
$runtimeYaml = Join-Path $configDir "clash-verge.yaml"

function Test-YamlValue {
    param([string]$Path, [string]$Pattern)
    if (-not (Test-Path $Path)) { return $false }
    $content = Get-Content -Raw -Encoding UTF8 $Path
    return ($content -match $Pattern)
}

function Set-YamlValue {
    param([string]$Path, [string]$Pattern, [string]$Line)
    $content = if (Test-Path $Path) { Get-Content -Raw -Encoding UTF8 $Path } else { "" }
    if ($content -match ('(?m)^' + [regex]::Escape($Line) + '[ \t]*\r?$')) {
        return $false
    }
    if ($content -match $Pattern) {
        $new = [regex]::Replace($content, $Pattern, $Line)
    } else {
        $new = if ($content) { $content.TrimEnd() + "`n" + $Line + "`n" } else { $Line + "`n" }
    }
    if ($new -ne $content) {
        $dir = Split-Path $Path -Parent
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Set-Content -Path $Path -Value $new -Encoding UTF8 -NoNewline
        return $true
    }
    return $false
}

$vergePortPattern = "(?m)^verge_mixed_port:[ \t]*${port}[ \t]*\r?$"
$mixedPortPattern = "(?m)^mixed-port:[ \t]*${port}[ \t]*\r?$"
$autoLaunchPattern = '(?m)^enable_auto_launch:\s*true\s*$'

$needsUpdate = -not (Test-YamlValue $vergeYaml $vergePortPattern) -or
    -not (Test-YamlValue $configYaml $mixedPortPattern) -or
    -not (Test-YamlValue $runtimeYaml $mixedPortPattern) -or
    -not (Test-YamlValue $vergeYaml $autoLaunchPattern)

# Only inspect port ownership when configuration needs to change.
$stopped = $false
$listeners = @()
if ($needsUpdate) {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}
foreach ($processId in $listeners) {
    if ($processId -eq $PID) { continue }
    $proc = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if (-not $proc) { continue }
    Write-Host "Stopping $($proc.ProcessName) (PID $processId) listening on port $port..."
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    $stopped = $true
}
if ($stopped) { Start-Sleep -Milliseconds 500 }

$changed = $false
$changed = (Set-YamlValue $vergeYaml '(?m)^verge_mixed_port:.*$' "verge_mixed_port: $port") -or $changed
$changed = (Set-YamlValue $vergeYaml '(?m)^enable_auto_launch:.*$' "enable_auto_launch: true") -or $changed
$changed = (Set-YamlValue $configYaml '(?m)^mixed-port:.*$' "mixed-port: $port") -or $changed
$changed = (Set-YamlValue $runtimeYaml '(?m)^mixed-port:.*$' "mixed-port: $port") -or $changed

# Clash Verge syncs the auto-launch setting to a scheduled task when its config
# changes in the UI, which does not happen when we edit verge.yaml directly.
# Fall back to the same HKCU Run entry the app itself uses when no task exists.
$exePath = Join-Path $env:ProgramFiles "Clash Verge\clash-verge.exe"
$tasks = @(Get-ScheduledTask -TaskName "Clash Verge", "Clash Verge (Admin)" -ErrorAction SilentlyContinue)
if ($tasks.Count -eq 0 -and (Test-Path $exePath)) {
    $runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    $runName = "Clash Verge Auto Launch"
    $expected = "`"$exePath`""
    $current = (Get-ItemProperty $runKey -ErrorAction SilentlyContinue).$runName
    if ($current -ne $expected) {
        if (-not (Test-Path $runKey)) { New-Item -Path $runKey -Force | Out-Null }
        Set-ItemProperty -Path $runKey -Name $runName -Value $expected
        $changed = $true
    }
}

if ($changed) {
    Write-Output 'BOOTSTRAP_STATUS=configured'
    Write-Host "Clash Verge configured: mixed port $port, auto-launch enabled"
} else {
    Write-Output 'BOOTSTRAP_STATUS=already-configured'
    Write-Host "Clash Verge already configured: mixed port $port, auto-launch enabled"
}
