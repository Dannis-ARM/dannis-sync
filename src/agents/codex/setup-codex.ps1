<#
.SYNOPSIS
Install or update Codex CLI, deploy proxy configuration and install Matt Pocock skills.
.DESCRIPTION
Uses the official Windows installer. Safe to rerun without administrator rights.
Existing launcher config.json, Codex config.toml and AGENTS.md are preserved.
The ChatGPT/Codex desktop app must be installed separately.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Write-SetupLog {
    param([string]$Message)
    Write-Host "[setup-codex] $Message"
}

function Invoke-CodexInstaller {
    param([Parameter(Mandatory = $true)][string]$InstallerPath)

    # Keep web proxy defaults local to this invocation.
    $PSDefaultParameterValues = @{} + $PSDefaultParameterValues
    $PSDefaultParameterValues['Invoke-WebRequest:Proxy'] = $env:HTTPS_PROXY
    $global:LASTEXITCODE = 0
    & $InstallerPath
    if ($global:LASTEXITCODE -ne 0) {
        throw "Official Codex installer failed (exit=$global:LASTEXITCODE)."
    }
}

function Resolve-CodexPath {
    param([Parameter(Mandatory = $true)][string]$ExpectedPath)

    # Prefer an existing command on PATH, then the installer-managed visible
    # binary, then versioned binaries created by the Codex desktop app.
    $command = Get-Command 'codex' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.Source -and (Test-Path -LiteralPath $command.Source)) {
        return $command.Source
    }

    $candidates = New-Object System.Collections.Generic.List[string]
    if (Test-Path -LiteralPath $ExpectedPath) { $candidates.Add($ExpectedPath) }
    $versionedRoot = Join-Path $env:LOCALAPPDATA 'OpenAI/Codex/bin'
    if (Test-Path -LiteralPath $versionedRoot) {
        $versioned = Get-ChildItem -LiteralPath $versionedRoot -Directory -ErrorAction SilentlyContinue |
            ForEach-Object { Join-Path $_.FullName 'codex.exe' } |
            Where-Object { Test-Path -LiteralPath $_ } |
            Sort-Object { (Get-Item -LiteralPath $_).LastWriteTime } -Descending
        foreach ($candidate in @($versioned)) { $candidates.Add($candidate) }
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

function Install-CodexSkills {
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$CodexPath)

    # Windows PowerShell wraps native stderr in error records even when redirected.
    # Check native exit codes explicitly instead of terminating on those records.
    $ErrorActionPreference = 'Continue'
    $null = & $CodexPath plugin add --help 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Codex CLI does not support plugin add; skipping Matt Pocock skills. Update Codex CLI and rerun install.'
        return
    }

    foreach ($arguments in @(
        ,@('plugin', 'marketplace', 'add', 'mattpocock/skills')
        ,@('plugin', 'add', 'mattpocock-skills@mattpocock')
    )) {
        Write-SetupLog "event=plugin_setup command=codex $($arguments -join ' ')"
        $output = & $CodexPath @arguments 2>&1
        $exitCode = $LASTEXITCODE
        $message = ($output | Out-String).Trim()
        if ($exitCode -ne 0) {
            if ($message -match '(?i)already (installed|registered|added)') {
                Write-SetupLog 'event=plugin_setup status=already_present'
                continue
            }
            throw "Codex plugin setup failed (exit=$exitCode): $message"
        }
        Write-SetupLog 'event=plugin_setup status=ready'
    }
}

try {
    if ($env:OS -ne 'Windows_NT') { throw 'This setup supports Windows only.' }
    if ($env:CODEX_HOME -and [IO.Path]::GetFullPath($env:CODEX_HOME) -ne [IO.Path]::GetFullPath((Join-Path $env:USERPROFILE '.codex'))) {
        throw 'Custom CODEX_HOME is not supported by the desktop proxy launcher.'
    }

    # Reuse the launcher deployment, config validation and .env merge logic.
    $global:LASTEXITCODE = 0
    & (Join-Path $PSScriptRoot 'codex-proxy.ps1') install
    if ($LASTEXITCODE -ne 0) { throw "Proxy setup failed (exit=$LASTEXITCODE)." }

    $config = Get-Content -Raw (Join-Path $env:LOCALAPPDATA 'codex-proxy/config.json') | ConvertFrom-Json
    $codexDir = Join-Path $env:USERPROFILE '.codex'
    $agentsPath = Join-Path $codexDir 'AGENTS.md'
    if (-not (Test-Path -LiteralPath $agentsPath)) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../AGENTS.md') -Destination $agentsPath -ErrorAction Stop
        Write-SetupLog 'event=config file=AGENTS.md status=installed'
    } else {
        Write-SetupLog 'event=config file=AGENTS.md status=preserved'
    }

    $savedEnv = @{}
    foreach ($key in @('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY', 'CODEX_NON_INTERACTIVE')) {
        $savedEnv[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
    }
    $installerPath = Join-Path ([IO.Path]::GetTempPath()) ("codex-setup-{0}.ps1" -f [Guid]::NewGuid().ToString('N'))
    try {
        $binDir = if ($env:CODEX_INSTALL_DIR) { $env:CODEX_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA 'Programs/OpenAI/Codex/bin' }
        $expectedCodexPath = Join-Path $binDir 'codex.exe'
        $codexPath = Resolve-CodexPath -ExpectedPath $expectedCodexPath

        if ($codexPath) {
            Write-SetupLog "event=cli_install status=already_installed path=$codexPath"
        } else {
            foreach ($key in @('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY')) {
                [Environment]::SetEnvironmentVariable($key, [string]$config.proxy, 'Process')
            }
            $noProxy = if ($config.PSObject.Properties['noProxy']) { [string]$config.noProxy } else { '' }
            [Environment]::SetEnvironmentVariable('NO_PROXY', $noProxy, 'Process')
            $env:CODEX_NON_INTERACTIVE = '1'
            
            Write-SetupLog 'event=cli_install step=downloading source=https://chatgpt.com/codex/install.ps1'
            Write-Host '[setup-codex] Downloading official Codex installer (this may take a moment over proxy)...' -ForegroundColor Cyan
            Invoke-WebRequest -UseBasicParsing -Uri 'https://chatgpt.com/codex/install.ps1' -Proxy $config.proxy -TimeoutSec 120 -OutFile $installerPath
            
            Write-SetupLog 'event=cli_install step=running_official_installer'
            Write-Host '[setup-codex] Running official Codex installer to download CLI binary...' -ForegroundColor Cyan
            Invoke-CodexInstaller -InstallerPath $installerPath
            $codexPath = Resolve-CodexPath -ExpectedPath $expectedCodexPath
        }

        if (-not $codexPath) { throw "Installed CLI not found: $expectedCodexPath" }
        & $codexPath --version
        if ($LASTEXITCODE -ne 0) { throw 'Codex CLI version verification failed.' }
        Install-CodexSkills -CodexPath $codexPath
        Write-SetupLog "event=setup status=complete cli=$codexPath"
        $visible = Get-Command codex -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($visible -and $visible.Source -ne $codexPath) {
            Write-Warning "PATH currently selects $($visible.Source). Open a new terminal and check Get-Command codex; the standalone CLI is at $codexPath."
        }
    } finally {
        foreach ($key in $savedEnv.Keys) {
            [Environment]::SetEnvironmentVariable($key, $savedEnv[$key], 'Process')
        }
        if (Test-Path -LiteralPath $installerPath) { Remove-Item -LiteralPath $installerPath -Force }
    }
} catch {
    Write-Error "[setup-codex] event=setup status=failed error=$($_.Exception.Message)"
    exit 1
}
