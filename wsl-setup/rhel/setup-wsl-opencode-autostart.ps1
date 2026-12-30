#Requires -Version 7.0
<#
.SYNOPSIS
Registers a Windows logon task that starts WSL and keeps it alive so the
in-WSL opencode-serve systemd unit (127.0.0.1:4096) stays reachable.

.DESCRIPTION
The scheduled task runs a hidden VBS wrapper that launches
`wsl.exe -d <distro> --exec /bin/sleep infinity`. Booting WSL starts systemd,
which starts the enabled opencode-serve unit installed by install-opencode.sh.
Idempotent: reports already-configured when the wrapper and task match.
#>
param(
    [string]$DistroName = "Rocky-9"
)

$ErrorActionPreference = "Stop"

if ($DistroName -notmatch '^[A-Za-z0-9._-]+$') {
    throw "Invalid WSL distro name: $DistroName"
}

$taskName = "WSL-OpenCode-Serve"
$vbsDir = Join-Path $env:LOCALAPPDATA "opencode"
$vbsPath = Join-Path $vbsDir "wsl-opencode-autostart.vbs"
$wscript = Join-Path $env:SystemRoot "System32\wscript.exe"
$user = "$env:USERDOMAIN\$env:USERNAME"
$vbsContent = @"
Set shell = CreateObject("WScript.Shell")
' Keep the WSL VM alive so the opencode-serve systemd unit stays reachable.
shell.Run "wsl.exe -d $DistroName --exec /bin/sleep infinity", 0, True
"@

function Normalize-Newlines([string]$Text) {
    return ($Text -replace "`r`n", "`n").TrimEnd("`n")
}

$changed = $false

$existingVbs = if (Test-Path -LiteralPath $vbsPath) { Get-Content -LiteralPath $vbsPath -Raw } else { $null }
if ($existingVbs -eq $null -or (Normalize-Newlines $existingVbs) -ne (Normalize-Newlines $vbsContent)) {
    New-Item -ItemType Directory -Force -Path $vbsDir | Out-Null
    Set-Content -LiteralPath $vbsPath -Value $vbsContent -Encoding ASCII
    $changed = $true
    Write-Host "Configured WSL autostart wrapper: $vbsPath"
}

$description = "Start $DistroName at logon and keep it running so opencode serve (127.0.0.1:4096) is always available"
$userPattern = "(^|\\)$([regex]::Escape($env:USERNAME))$"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$taskMatches = $false
if ($task) {
    $actions = @($task.Actions)
    $triggers = @($task.Triggers)
    $settings = $task.Settings
    $principal = $task.Principal
    $taskMatches = ($actions.Count -eq 1) -and
        ($actions[0].Execute -ieq $wscript) -and
        ($actions[0].Arguments -eq "`"$vbsPath`"") -and
        ($triggers.Count -eq 1) -and
        ($triggers[0].CimClass.CimClassName -eq "MSFT_TaskLogonTrigger") -and
        ($triggers[0].UserId -match $userPattern) -and
        ($principal.UserId -match $userPattern) -and
        ($principal.LogonType -eq "Interactive") -and
        ($principal.RunLevel -eq "Limited") -and
        ($settings.Hidden -eq $true) -and
        ($settings.Enabled -eq $true) -and
        ($settings.DisallowStartIfOnBatteries -eq $false) -and
        ($settings.StopIfGoingOnBatteries -eq $false) -and
        ($settings.ExecutionTimeLimit -eq "PT0S") -and
        ($task.Description -eq $description)
}

if (-not $taskMatches) {
    $action = New-ScheduledTaskAction -Execute $wscript -Argument "`"$vbsPath`""
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $settings = New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Description $description `
        -Force | Out-Null
    $changed = $true
    Write-Host "Registered scheduled task: $taskName"
}

if ($changed) {
    Write-Output "BOOTSTRAP_STATUS=configured"
} else {
    Write-Host "WSL OpenCode autostart already configured: $taskName"
    Write-Output "BOOTSTRAP_STATUS=already-configured"
}
