---
name: opencode-go
description: Use OpenCode Go when asked to call DeepSeek or delegate a task to it.
---

- Use Flash Fast first. If the call fails, retry once with Flash. Avoid repeating completed actions.
- Honor explicit model choices. Stay on `opencode-go/` and report failure if no allowed retry remains.

## Command line

Run from the intended working directory. Pass the prompt as one argument.

```powershell
opencode run --model opencode-go/deepseek-v4.1-flash-fast "Explain how git diff --cached works."
```

To request standard Flash explicitly, use:

```powershell
opencode run --model opencode-go/deepseek-v4.1-flash "Explain how git diff --cached works."
```

## PowerShell script example

For a read-only prompt with no explicit model choice, save this as `ask-deepseek.ps1` and run `./ask-deepseek.ps1 "Explain how git diff --cached works."`. For tasks with side effects, check what completed before retrying.

```powershell
param([Parameter(Mandatory)][string]$Prompt)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
opencode run --model opencode-go/deepseek-v4.1-flash-fast $Prompt
if ($LASTEXITCODE -ne 0) {
    Write-Warning "event=deepseek_retry exit_code=$LASTEXITCODE"
    opencode run --model opencode-go/deepseek-v4.1-flash $Prompt
}
exit $LASTEXITCODE
```

Check the available model IDs with `opencode models | Select-String 'opencode-go/deepseek'` and the invocation options with `opencode run --help`.
