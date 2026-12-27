#Requires -Version 7.0
param(
    [Parameter(Mandatory)][string]$Task,
    [ValidateRange(1, 1800)][int]$TimeoutSeconds = 120
)
$ErrorActionPreference = 'Stop'
$command = Get-Command opencode -CommandType Application
$models = 'opencode-go/deepseek-v4.1-flash-fast', 'opencode-go/deepseek-v4.1-flash'
foreach ($model in $models) {
    $start = [Diagnostics.ProcessStartInfo]::new($command.Source)
    $start.UseShellExecute = $false
    $start.Environment['OPENCODE_CONFIG_CONTENT'] = '{"permission":{"*":"deny"}}'
    $prompt = "Return your work in the response. Do not use tools, edit files, or delegate. Task: $Task"
    foreach ($argument in @('run', '--standalone', '--model', $model, $prompt)) {
        $start.ArgumentList.Add($argument)
    }
    [Console]::Error.WriteLine("event=deepseek_started model=$model")
    $process = [Diagnostics.Process]::Start($start)
    try {
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            if (-not $process.HasExited) { $process.Kill($true) }
            throw "event=deepseek_timeout model=$model timeout_seconds=$TimeoutSeconds"
        }
        if ($process.ExitCode -eq 0) { return }
        [Console]::Error.WriteLine("event=deepseek_failed model=$model exit_code=$($process.ExitCode)")
    } finally {
        $process.Dispose()
    }
}
throw 'event=deepseek_unavailable'
