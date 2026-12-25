param([string]$SetupPath = "$PSScriptRoot/../src/tools/clash-verge/configure-clash-verge.ps1")
$ErrorActionPreference = 'Stop'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('clash-config-' + [guid]::NewGuid())
$previousAppData = $env:APPDATA
$previousProgramFiles = $env:ProgramFiles
$probe = @{ queries = 0 }
function Get-NetTCPConnection { $probe.queries++; return @() }
function Start-Sleep { throw 'No process was stopped; sleeping is unnecessary.' }
function Get-ScheduledTask {
    param($TaskName)
    if (@($TaskName).Count -ne 2) { throw 'Scheduled task lookup must use exact names.' }
    return [pscustomobject]@{ TaskName = 'Clash Verge' }
}
try {
    $env:APPDATA = $fixture
    $env:ProgramFiles = $fixture
    $configDir = Join-Path $fixture 'io.github.clash-verge-rev.clash-verge-rev'
    $null = New-Item -ItemType Directory -Path $configDir -Force
    Set-Content (Join-Path $configDir 'verge.yaml') "verge_mixed_port: 7890`nenable_auto_launch: true"
    foreach ($name in 'config.yaml', 'clash-verge.yaml') {
        Set-Content (Join-Path $configDir $name) 'mixed-port: 7890'
    }
    $before = (Get-Item (Join-Path $configDir 'verge.yaml')).LastWriteTimeUtc
    & $SetupPath
    if ($probe.queries) { throw 'Already configured setup queried TCP ownership.' }
    if ((Get-Item (Join-Path $configDir 'verge.yaml')).LastWriteTimeUtc -ne $before) {
        throw 'Unchanged configuration was rewritten.'
    }
    Set-Content (Join-Path $configDir 'config.yaml') 'mixed-port: 7891'
    & $SetupPath
    if ($probe.queries -ne 1) { throw 'Wrong port was not detected.' }
    if ((Get-Content (Join-Path $configDir 'config.yaml') -Raw).Trim() -ne 'mixed-port: 7890') {
        throw 'Wrong port was not repaired.'
    }
    Write-Output 'PASS: no redundant TCP query, exact task lookup, unchanged files and wrong-port repair'
} finally {
    $env:APPDATA = $previousAppData
    $env:ProgramFiles = $previousProgramFiles
    if (Test-Path $fixture) { Remove-Item -LiteralPath $fixture -Recurse -Force }
}

