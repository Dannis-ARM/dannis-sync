$ErrorActionPreference = "Stop"

<#
.SYNOPSIS
Installs and configures Claude Code settings.

.DESCRIPTION
Deploys status_line.py and configures statusLine and notification hooks
in the global ~/.claude/settings.json. Existing hooks are preserved;
sound hooks are appended when absent.
#>

# Resolve paths
$sourcePy = Join-Path $PSScriptRoot "claude-cfgs\status_line\status_line.py"
$userClaudeDir = Join-Path $env:USERPROFILE ".claude"
$soundCmd = "powershell.exe -Command `"(New-Object Media.SoundPlayer 'C:\Windows\Media\notify.wav').PlaySync()`""

function Deploy-ClaudeConfig {
    param(
        [Parameter(Mandatory)]
        [string]$ClaudeDir,
        [Parameter(Mandatory)]
        [string]$CommandPath
    )

    $targetDir = Join-Path $ClaudeDir "status_lines"
    $targetPy = Join-Path $targetDir "status_line.py"
    $settingsFile = Join-Path $ClaudeDir "settings.json"

    # Deploy status_line.py
    New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
    $fileChanged = -not (Test-Path $targetPy) -or
        (Get-FileHash $sourcePy).Hash -ne (Get-FileHash $targetPy).Hash
    if ($fileChanged) { Copy-Item $sourcePy $targetPy -Force }
    Write-Host "Deployed status_line.py -> $targetPy"

    # Use Python to update JSON - simple and reliable
    $env:CC_SETTINGS_FILE = $settingsFile
    $env:CC_STATUS_CMD = $CommandPath
    $env:CC_SOUND_CMD = $soundCmd
    $env:CC_FILE_CHANGED = [string]$fileChanged

    $pythonScript = @"
import copy, json, os
settings_file = os.environ['CC_SETTINGS_FILE']
cmd = os.environ['CC_STATUS_CMD']
sound_cmd = os.environ['CC_SOUND_CMD']

if os.path.exists(settings_file):
    with open(settings_file, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)
else:
    data = {}

original = copy.deepcopy(data)
data['statusLine'] = {'type': 'command', 'command': cmd, 'padding': 0}

hooks = data.setdefault('hooks', {})

def has_command(entries, command):
    return any(h.get('command') == command
               for entry in entries
               for h in entry.get('hooks', []))

def ensure_hook(event, entry):
    entries = hooks.setdefault(event, [])
    if not has_command(entries, sound_cmd):
        entries.append(entry)

ensure_hook('Stop', {'hooks': [{'type': 'command', 'command': sound_cmd}]})
ensure_hook('Notification', {'matcher': '', 'hooks': [{'type': 'command', 'command': sound_cmd}]})

changed = data != original
if changed:
    with open(settings_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
status = 'configured' if changed or os.environ['CC_FILE_CHANGED'] == 'True' else 'already-configured'
print('BOOTSTRAP_STATUS=' + status)
"@
    $pythonScript | python -
    $code = $LASTEXITCODE
    Remove-Item Env:CC_SETTINGS_FILE, Env:CC_STATUS_CMD, Env:CC_SOUND_CMD, Env:CC_FILE_CHANGED -ErrorAction SilentlyContinue
    if ($code -ne 0) { throw "event=claude_config_failed exit_code=$code" }
    Write-Host "Configured statusLine and hooks in $settingsFile"
}

# Check dependencies
if (-not (Test-Path $sourcePy)) {
    Write-Error "Source not found: $sourcePy"
    exit 1
}
if (-not (Get-Command "python" -ErrorAction SilentlyContinue)) {
    Write-Error "python not found"
    exit 1
}

# Deploy globally
Deploy-ClaudeConfig `
    -ClaudeDir $userClaudeDir `
    -CommandPath "uv run ~/.claude/status_lines/status_line.py"

Write-Host ""
Write-Host "Claude config installed successfully"
