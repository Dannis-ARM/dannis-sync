<#
.SYNOPSIS
Launch the ChatGPT/Codex desktop app through a per-app proxy without touching the Windows system proxy.

.DESCRIPTION
Subcommands (default: launch):
  launch     Start the app with process-scoped proxy env vars and --proxy-server.
  install    Deploy the launcher to %LOCALAPPDATA%\codex-proxy, create shortcuts, register HKCU Run autostart, sync ~/.codex/.env.
  uninstall  Remove shortcuts, HKCU Run value and the deployed launcher (leaves ~/.codex/.env untouched).
  status     Show config, running instance, proxy connections, shortcuts, Run value, env file and startup task state.

Idempotent and safe to re-run. No administrator rights required.

.PARAMETER Action
Subcommand to run: launch (default), install, uninstall, or status.

.PARAMETER Restart
For launch: stop a running ChatGPT instance first and relaunch it with the proxy configuration.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('launch', 'install', 'uninstall', 'status')]
    [string]$Action = 'launch',

    [switch]$Restart
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$AppName = 'ChatGPT (Proxy)'
$InstallDir = Join-Path $env:LOCALAPPDATA 'codex-proxy'
$ConfigPath = Join-Path $PSScriptRoot 'config.json'
$AliasPath = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\chatgpt-desktop.exe'
$IconPath = Join-Path $InstallDir 'chatgpt.ico'
$CodexEnvPath = Join-Path $env:USERPROFILE '.codex\.env'
$StartupTaskKey = 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\OpenAI.Codex_2p2nqsd0c76g0\App'
$RunKeyPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$LegacyStartupShortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\$AppName.lnk"
$PowershellPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

function Write-Log {
    param([string]$Message)
    Write-Host ("[codex-proxy] {0}" -f $Message)
}

function Get-LauncherConfig {
    param([string]$Path = $ConfigPath)
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Config not found: $Path"
    }
    $raw = [System.IO.File]::ReadAllText($Path)
    try {
        $cfg = $raw | ConvertFrom-Json
    } catch {
        throw "Invalid JSON in ${Path}: $($_.Exception.Message)"
    }
    if ($null -eq $cfg.PSObject.Properties['proxy']) {
        throw "config.json: missing 'proxy'"
    }
    $proxy = [string]$cfg.proxy
    if ([string]::IsNullOrWhiteSpace($proxy)) {
        throw "config.json: 'proxy' must be a non-empty string"
    }
    $uri = $null
    if (-not [Uri]::TryCreate($proxy, [UriKind]::Absolute, [ref]$uri)) {
        throw "config.json: 'proxy' must be an absolute URL, got: $proxy"
    }
    if (@('http', 'https', 'socks5', 'socks5h') -notcontains $uri.Scheme) {
        throw "config.json: unsupported proxy scheme '$($uri.Scheme)'"
    }
    $noProxy = ''
    if ($null -ne $cfg.PSObject.Properties['noProxy'] -and $null -ne $cfg.noProxy) {
        $noProxy = [string]$cfg.noProxy
    }
    $extraArgs = @()
    if ($null -ne $cfg.PSObject.Properties['extraArgs'] -and $null -ne $cfg.extraArgs) {
        foreach ($item in @($cfg.extraArgs)) {
            if ($null -ne $item) { $extraArgs += [string]$item }
        }
    }
    return [pscustomobject]@{
        Proxy     = $proxy
        NoProxy   = $noProxy
        ExtraArgs = $extraArgs
        ProxyHost = $uri.Host
        ProxyPort = $uri.Port
    }
}

function Get-ShortcutPaths {
    $startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    $desktop = [Environment]::GetFolderPath('Desktop')
    return @(
        (Join-Path $startMenu "$AppName.lnk"),
        (Join-Path $desktop "$AppName.lnk")
    )
}

function Get-LauncherCommandLine {
    param([string]$ScriptPath)
    $arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" launch' -f $ScriptPath
    return ('"{0}" {1}' -f $PowershellPath, $arguments)
}

function Get-RunValue {
    if (-not (Test-Path -LiteralPath $RunKeyPath)) { return $null }
    $props = Get-ItemProperty -Path $RunKeyPath -ErrorAction SilentlyContinue
    if ($null -eq $props) { return $null }
    $prop = $props.PSObject.Properties[$AppName]
    if ($null -eq $prop) { return $null }
    return [string]$prop.Value
}

function Set-RunAutostart {
    param([string]$ScriptPath)
    if (-not (Test-Path -LiteralPath $RunKeyPath)) {
        New-Item -Path $RunKeyPath -Force | Out-Null
    }
    $commandLine = Get-LauncherCommandLine -ScriptPath $ScriptPath
    $existing = Get-RunValue
    if ($existing -eq $commandLine) {
        return 'unchanged'
    }
    Set-ItemProperty -Path $RunKeyPath -Name $AppName -Value $commandLine -Type String
    return 'updated'
}

function Remove-RunAutostart {
    $existing = Get-RunValue
    if ($null -eq $existing) { return $false }
    Remove-ItemProperty -Path $RunKeyPath -Name $AppName -ErrorAction SilentlyContinue
    return $true
}

function New-LauncherShortcut {
    param([string]$ShortcutPath, [string]$ScriptPath)
    $parent = Split-Path -Parent $ShortcutPath
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" launch' -f $ScriptPath
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath = $PowershellPath
    $shortcut.Arguments = $arguments
    $shortcut.WorkingDirectory = Split-Path -Parent $ScriptPath
    $shortcut.WindowStyle = 7
    $shortcut.Description = 'Launch ChatGPT/Codex desktop app through the configured proxy'
    if (Test-Path -LiteralPath $IconPath) {
        $shortcut.IconLocation = "$IconPath,0"
    }
    $shortcut.Save()
}

function Install-BundledIcon {
    param([string]$SourcePath, [string]$TargetPath)
    if (-not (Test-Path -LiteralPath $SourcePath)) { return $false }
    if ([System.IO.Path]::GetFullPath($SourcePath) -ne [System.IO.Path]::GetFullPath($TargetPath)) {
        $needsCopy = $true
        if (Test-Path -LiteralPath $TargetPath) {
            try {
                $needsCopy = (Get-FileHash -LiteralPath $SourcePath -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $TargetPath -Algorithm SHA256).Hash
            } catch {
                $needsCopy = $true
            }
        }
        if ($needsCopy) {
            Copy-Item -LiteralPath $SourcePath -Destination $TargetPath -Force
        }
    }
    return $true
}

function Get-CodexStartupTaskState {
    if (-not (Test-Path -LiteralPath $StartupTaskKey)) { return 'absent' }
    $state = (Get-ItemProperty -Path $StartupTaskKey -ErrorAction SilentlyContinue).State
    switch ($state) {
        0 { return 'disabled' }
        1 { return 'disabled-by-user' }
        2 { return 'enabled' }
        3 { return 'disabled-by-policy' }
        4 { return 'enabled-by-policy' }
        default { return "unknown($state)" }
    }
}

function Get-CodexProcesses {
    return @(Get-Process -Name 'ChatGPT' -ErrorAction SilentlyContinue)
}

function Get-ChatGPTMainProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name='ChatGPT.exe'" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and ($_.CommandLine -notmatch '--type=')
    })
}

function Test-ProxyFlag {
    param([string]$CommandLine, [string]$Proxy)
    if ([string]::IsNullOrEmpty($CommandLine)) { return $false }
    return ($CommandLine.IndexOf("--proxy-server=$Proxy", [System.StringComparison]::OrdinalIgnoreCase) -ge 0)
}

function Set-CodexEnvFile {
    param([string]$EnvPath, [pscustomobject]$Config)
    $envDir = Split-Path -Parent $EnvPath
    if (-not (Test-Path -LiteralPath $envDir)) {
        New-Item -ItemType Directory -Force -Path $envDir | Out-Null
    }

    $desired = [ordered]@{
        HTTP_PROXY  = $Config.Proxy
        HTTPS_PROXY = $Config.Proxy
        ALL_PROXY   = $Config.Proxy
    }
    if (-not [string]::IsNullOrWhiteSpace($Config.NoProxy)) {
        $desired['NO_PROXY'] = $Config.NoProxy
    }

    $existing = ''
    if (Test-Path -LiteralPath $EnvPath) {
        $existing = [System.IO.File]::ReadAllText($EnvPath)
    }

    $newline = "`r`n"
    if ($existing -and ($existing -notmatch "`r`n")) { $newline = "`n" }

    $lines = New-Object System.Collections.Generic.List[string]
    if ($existing) {
        foreach ($line in ($existing -split "\r?\n")) { $lines.Add($line) }
        while ($lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq '') {
            $lines.RemoveAt($lines.Count - 1)
        }
    }

    foreach ($key in $desired.Keys) {
        $pattern = '^\s*' + [regex]::Escape($key) + '\s*='
        $replacement = "$key=$($desired[$key])"
        $matched = $false
        for ($i = $lines.Count - 1; $i -ge 0; $i--) {
            if ($lines[$i] -match $pattern) {
                if (-not $matched) {
                    $lines[$i] = $replacement
                    $matched = $true
                } else {
                    $lines.RemoveAt($i)
                }
            }
        }
        if (-not $matched) { $lines.Add($replacement) }
    }

    $content = ''
    if ($lines.Count -gt 0) { $content = ($lines -join $newline) + $newline }

    if ($content -eq $existing) { return 'unchanged' }

    $backupPath = "$EnvPath.codex-proxy.bak"
    if ($existing -and -not (Test-Path -LiteralPath $backupPath)) {
        Copy-Item -LiteralPath $EnvPath -Destination $backupPath -Force
    }
    [System.IO.File]::WriteAllText($EnvPath, $content, (New-Object System.Text.UTF8Encoding($false)))
    return 'updated'
}

function Get-CodexEnvValues {
    param([string]$EnvPath)
    $values = [ordered]@{
        HTTP_PROXY  = $null
        HTTPS_PROXY = $null
        ALL_PROXY   = $null
        NO_PROXY    = $null
    }
    if (-not (Test-Path -LiteralPath $EnvPath)) { return $values }
    $lines = [System.IO.File]::ReadAllLines($EnvPath)
    foreach ($key in @($values.Keys)) {
        $pattern = '^\s*' + [regex]::Escape($key) + '\s*=\s*(.*)$'
        foreach ($line in $lines) {
            if ($line -match $pattern) {
                $values[$key] = $Matches[1].Trim().Trim('"').Trim("'")
                break
            }
        }
    }
    return $values
}

function Invoke-Launch {
    param([switch]$Restart)
    $cfg = Get-LauncherConfig
    if (-not (Test-Path -LiteralPath $AliasPath)) {
        throw "App execution alias not found: $AliasPath (is the ChatGPT/Codex desktop app installed?)"
    }

    $running = @(Get-CodexProcesses)
    if ($running.Count -gt 0) {
        $runningIds = @($running | ForEach-Object { $_.Id })
        $mains = @(Get-ChatGPTMainProcesses)
        $proxied = @($mains | Where-Object { Test-ProxyFlag -CommandLine $_.CommandLine -Proxy $cfg.Proxy })
        if (-not $Restart -and $proxied.Count -gt 0) {
            Write-Log "Already running with proxy: pid=$($proxied[0].ProcessId) proxy=$($cfg.Proxy)"
            return
        }
        if (-not $Restart) {
            throw "ChatGPT is already running (pid=$($runningIds -join ',')). It may not use the proxy configuration. Quit it completely (including tray), or run: codex-proxy.ps1 launch -Restart"
        }
        Write-Log "Stopping existing ChatGPT processes: $($runningIds -join ',')"
        foreach ($proc in $running) {
            try { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue } catch { }
        }
        $deadline = (Get-Date).AddSeconds(10)
        while (@(Get-CodexProcesses).Count -gt 0 -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 250
        }
        if (@(Get-CodexProcesses).Count -gt 0) {
            throw 'Failed to stop existing ChatGPT processes'
        }
    }

    if (-not [string]::IsNullOrWhiteSpace($cfg.NoProxy)) {
        $env:NO_PROXY = $cfg.NoProxy
    } else {
        Remove-Item Env:NO_PROXY -ErrorAction SilentlyContinue
    }
    $env:HTTP_PROXY = $cfg.Proxy
    $env:HTTPS_PROXY = $cfg.Proxy
    $env:ALL_PROXY = $cfg.Proxy

    $arguments = @("--proxy-server=$($cfg.Proxy)")
    foreach ($extra in $cfg.ExtraArgs) {
        if ($extra -match '\s') {
            $arguments += ('"' + ($extra -replace '"', '\"') + '"')
        } else {
            $arguments += $extra
        }
    }
    Write-Log "Starting ChatGPT via $AliasPath (proxy=$($cfg.Proxy))"
    $started = Start-Process -FilePath $AliasPath -ArgumentList $arguments -WorkingDirectory $env:USERPROFILE -PassThru
    Write-Log "Launched pid=$($started.Id)"
}

function Invoke-Install {
    if (-not (Test-Path -LiteralPath $InstallDir)) {
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    }
    $targetScript = Join-Path $InstallDir 'codex-proxy.ps1'
    $targetConfig = Join-Path $InstallDir 'config.json'

    $sourceScript = $PSCommandPath
    if ([System.IO.Path]::GetFullPath($sourceScript) -ne [System.IO.Path]::GetFullPath($targetScript)) {
        Copy-Item -LiteralPath $sourceScript -Destination $targetScript -Force
    }

    if (-not (Test-Path -LiteralPath $targetConfig)) {
        if (-not (Test-Path -LiteralPath $ConfigPath)) {
            throw "Config not found next to installer: $ConfigPath"
        }
        Copy-Item -LiteralPath $ConfigPath -Destination $targetConfig -Force
        Write-Log "Installed config: $targetConfig"
    } else {
        Write-Log "Keeping existing config: $targetConfig"
    }

    $cfg = Get-LauncherConfig -Path $targetConfig

    $sourceIcon = Join-Path $PSScriptRoot 'chatgpt.ico'
    if (Install-BundledIcon -SourcePath $sourceIcon -TargetPath $IconPath) {
        Write-Log "Installed bundled icon: $IconPath"
    } else {
        Write-Warning "Bundled icon not found: $sourceIcon; shortcuts will use the default PowerShell icon."
    }

    foreach ($shortcutPath in Get-ShortcutPaths) {
        New-LauncherShortcut -ShortcutPath $shortcutPath -ScriptPath $targetScript
        Write-Log "Shortcut ready: $shortcutPath"
    }

    $runState = Set-RunAutostart -ScriptPath $targetScript
    Write-Log "HKCU Run autostart ($AppName): $runState"
    if (Test-Path -LiteralPath $LegacyStartupShortcut) {
        Remove-Item -LiteralPath $LegacyStartupShortcut -Force
        Write-Log "Removed legacy Startup shortcut: $LegacyStartupShortcut"
    }

    $envState = Set-CodexEnvFile -EnvPath $CodexEnvPath -Config $cfg
    Write-Log "Codex .env ($CodexEnvPath): $envState"

    $taskState = Get-CodexStartupTaskState
    if ($taskState -eq 'enabled' -or $taskState -eq 'enabled-by-policy') {
        Write-Warning "The original OpenAI.Codex startup task is enabled ($taskState). Disable it under Settings > Apps > Startup (or Task Manager > Startup apps), otherwise the app may start without the proxy before this launcher runs."
    } else {
        Write-Log "Original OpenAI.Codex startup task: $taskState"
    }

    if (-not (Test-Path -LiteralPath $AliasPath)) {
        Write-Warning "App execution alias not found: $AliasPath. The launcher will work after the ChatGPT/Codex desktop app is installed."
    }
    Write-Log "Install complete: $targetScript"
}

function Invoke-Uninstall {
    foreach ($shortcutPath in Get-ShortcutPaths) {
        if (Test-Path -LiteralPath $shortcutPath) {
            Remove-Item -LiteralPath $shortcutPath -Force
            Write-Log "Removed shortcut: $shortcutPath"
        } else {
            Write-Log "Shortcut not found: $shortcutPath"
        }
    }

    if (Remove-RunAutostart) {
        Write-Log "Removed HKCU Run autostart: $AppName"
    } else {
        Write-Log "HKCU Run autostart not found: $AppName"
    }
    if (Test-Path -LiteralPath $LegacyStartupShortcut) {
        Remove-Item -LiteralPath $LegacyStartupShortcut -Force
        Write-Log "Removed legacy Startup shortcut: $LegacyStartupShortcut"
    }

    $selfPath = ''
    if ($PSCommandPath) { $selfPath = [System.IO.Path]::GetFullPath($PSCommandPath) }
    $installRoot = [System.IO.Path]::GetFullPath($InstallDir)
    if (Test-Path -LiteralPath $InstallDir) {
        $runningFromInstall = $selfPath.StartsWith($installRoot, [System.StringComparison]::OrdinalIgnoreCase)
        if ($runningFromInstall) {
            foreach ($name in @('config.json', 'codex-proxy.ps1', '.launch.json')) {
                $file = Join-Path $InstallDir $name
                if (Test-Path -LiteralPath $file) {
                    Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
                }
            }
            if ((Get-ChildItem -LiteralPath $InstallDir -Force -ErrorAction SilentlyContinue | Measure-Object).Count -eq 0) {
                Remove-Item -LiteralPath $InstallDir -Force -ErrorAction SilentlyContinue
            }
        } else {
            Remove-Item -LiteralPath $InstallDir -Recurse -Force
        }
        Write-Log "Removed install directory: $InstallDir"
    } else {
        Write-Log "Install directory not found: $InstallDir"
    }

    Write-Log "Left Codex .env untouched: $CodexEnvPath"
    $taskState = Get-CodexStartupTaskState
    if ($taskState -eq 'enabled' -or $taskState -eq 'enabled-by-policy') {
        Write-Warning "The original OpenAI.Codex startup task is still enabled ($taskState)."
    }
    Write-Log 'Uninstall complete'
}

function Invoke-Status {
    Write-Log "Config: $ConfigPath"
    $cfg = $null
    try {
        $cfg = Get-LauncherConfig
        Write-Log "  proxy=$($cfg.Proxy)"
        Write-Log "  noProxy=$($cfg.NoProxy)"
        Write-Log "  extraArgs=$($cfg.ExtraArgs -join ' ')"
    } catch {
        Write-Log "  ERROR: $($_.Exception.Message)"
    }

    Write-Log "Launcher installed: $(Test-Path -LiteralPath (Join-Path $InstallDir 'codex-proxy.ps1')) ($InstallDir)"
    Write-Log "App alias: $(Test-Path -LiteralPath $AliasPath) ($AliasPath)"

    foreach ($shortcutPath in Get-ShortcutPaths) {
        Write-Log "Shortcut: $(Test-Path -LiteralPath $shortcutPath) $shortcutPath"
    }
    $runValue = Get-RunValue
    if ($null -eq $runValue) {
        Write-Log "HKCU Run autostart ($AppName): missing"
    } else {
        Write-Log "HKCU Run autostart ($AppName): $runValue"
    }
    Write-Log "Legacy Startup shortcut: $(Test-Path -LiteralPath $LegacyStartupShortcut) $LegacyStartupShortcut"

    $running = @(Get-CodexProcesses)
    if ($running.Count -eq 0) {
        Write-Log 'Running: no ChatGPT process'
    } else {
        $ids = @($running | ForEach-Object { $_.Id })
        Write-Log "Running: ChatGPT pid=$($ids -join ',')"
        $mainProcs = @(Get-ChatGPTMainProcesses)
        foreach ($mainProc in $mainProcs) {
            Write-Log "Main process: pid=$($mainProc.ProcessId) cmd=$($mainProc.CommandLine)"
        }
        if ($null -ne $cfg) {
            $flagPresent = @($mainProcs | Where-Object { Test-ProxyFlag -CommandLine $_.CommandLine -Proxy $cfg.Proxy }).Count -gt 0
            Write-Log "Proxy flag present in main process: $flagPresent"
        }
        if ($null -ne $cfg) {
            $allIds = @($running | ForEach-Object { $_.Id })
            foreach ($codexProc in @(Get-Process -Name 'codex' -ErrorAction SilentlyContinue)) {
                $allIds += $codexProc.Id
            }
            $connections = @(Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object {
                ($allIds -contains $_.OwningProcess) -and ($_.State -eq 'Established') -and ($_.RemotePort -eq $cfg.ProxyPort)
            })
            Write-Log "Connections to proxy port $($cfg.ProxyPort): $($connections.Count)"
        }
    }

    Write-Log "Codex .env: $CodexEnvPath"
    $envValues = Get-CodexEnvValues -EnvPath $CodexEnvPath
    foreach ($key in $envValues.Keys) {
        Write-Log "  $key=$($envValues[$key])"
    }
    Write-Log "Original OpenAI.Codex startup task: $(Get-CodexStartupTaskState)"
}

try {
    switch ($Action) {
        'launch' { Invoke-Launch -Restart:$Restart }
        'install' { Invoke-Install }
        'uninstall' { Invoke-Uninstall }
        'status' { Invoke-Status }
    }
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
