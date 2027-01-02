---
name: codex
description: Use Codex CLI when asked to call Codex, OpenAI, or GPT-6.2 Sol, or to delegate a task to Codex.
---

- Default to model `gpt-6.2-sol` with reasoning effort `low`. Honor any explicit model or effort choice instead.
- Use `codex exec` for non-interactive runs. Start in the intended working directory and pass the prompt as one argument.
- Pick the sandbox deliberately: `read-only` for analysis and explanation, `workspace-write` only when the task must change the workspace.
- Check the exit code. Before retrying a task with side effects, verify what already completed.

## Command line

Run from the intended working directory. Pass the prompt as one argument.

```powershell
codex exec --model gpt-6.2-sol --effort low --sandbox read-only -c 'approval_policy="never"' "Explain how git diff --cached works."
```

For tasks that edit the workspace, switch the sandbox:

```powershell
codex exec --model gpt-6.2-sol --effort low --sandbox workspace-write -c 'approval_policy="never"' "Fix the failing test in tests/test_summary.py."
```

Add `--skip-git-repo-check` when running outside a Git repository. Change `--model` or `--effort` to honor an explicit model or reasoning effort request.

## PowerShell script example

For a read-only prompt with the default model and effort, save this as `ask-codex.ps1` and run `./ask-codex.ps1 "Explain how git diff --cached works."`. For tasks with side effects, check what completed before retrying.

```powershell
param(
    [Parameter(Mandatory)][string]$Prompt,
    [string]$Model = 'gpt-6.2-sol',
    [string]$Effort = 'low',
    [ValidateSet('read-only', 'workspace-write')][string]$Sandbox = 'read-only'
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
codex exec --model $Model --effort $Effort --sandbox $Sandbox --color never -c 'approval_policy="never"' $Prompt
if ($LASTEXITCODE -ne 0) {
    Write-Warning "event=codex_failed exit_code=$LASTEXITCODE model=$Model effort=$Effort sandbox=$Sandbox"
}
exit $LASTEXITCODE
```

Check the available options with `codex exec --help`. `~/.codex/config.toml` holds the configured defaults (`model`, `model_reasoning_effort`). If `codex` is not on PATH, invoke the standalone CLI at `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe`. Never add `--dangerously-bypass-approvals-and-sandbox` unless the caller is already isolated.
