$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$setupPath = Join-Path $PSScriptRoot '../../src/agents/codex/setup-codex.ps1'
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $setupPath, [ref]$tokens, [ref]$parseErrors
)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }

# Exercise the real function without downloading or installing Codex.
$fn = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
        $node.Name -eq 'Invoke-CodexInstaller'
}, $true)
if (-not $fn) { throw 'Installer invocation function not found.' }
Invoke-Expression $fn.Extent.Text
$installerPath = Join-Path ([IO.Path]::GetTempPath()) ("codex test's {0}.ps1" -f [Guid]::NewGuid().ToString('N'))
$previousProxy = $env:HTTPS_PROXY
try {
    $env:HTTPS_PROXY = 'http://127.0.0.1:17890'
    @'
if ($PSDefaultParameterValues['Invoke-WebRequest:Proxy'] -ne 'http://127.0.0.1:17890') {
    throw 'Proxy default was not passed to the installer.'
}
Write-Output 'installer-invoked'
'@ | Set-Content -LiteralPath $installerPath -Encoding UTF8
    $result = Invoke-CodexInstaller -InstallerPath $installerPath
    if ($result -notcontains 'installer-invoked') {
        throw 'Installer invocation failed with a path containing spaces and an apostrophe.'
    }

    'exit 23' | Set-Content -LiteralPath $installerPath -Encoding UTF8
    $failed = $false
    try { Invoke-CodexInstaller -InstallerPath $installerPath } catch {
        if ($_.Exception.Message -notmatch 'exit=23') { throw }
        $failed = $true
    }
    if (-not $failed) { throw 'Installer failure was not reported.' }
    'throw "installer test failure"' | Set-Content -LiteralPath $installerPath -Encoding UTF8
    $failed = $false
    try { Invoke-CodexInstaller -InstallerPath $installerPath } catch { $failed = $true }
    if (-not $failed) { throw 'Installer exception was not propagated.' }
    Write-Output 'PASS: installer invocation, proxy forwarding, quoted paths and failure exit code'
} finally {
    $env:HTTPS_PROXY = $previousProxy
    if (Test-Path -LiteralPath $installerPath) { Remove-Item -LiteralPath $installerPath -Force }
}
