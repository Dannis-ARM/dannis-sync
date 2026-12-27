---
name: deepseek-delegate
description: Delegate independent engineering work to DeepSeek via OpenCode when a separate review, investigation, test draft, translation, or repetitive change would materially help.
---

# DeepSeek delegation

Use for well-scoped work with clear acceptance criteria. Skip routine questions and small edits. Codex owns the plan, architecture, security decisions, integration and final verification.

Provide only authorized, non-sensitive context. Omit credentials and restricted code. Ask for findings, tests, or a patch in the response. The runner denies tool permissions, so supply the relevant excerpts yourself. Codex applies verified patches only within the assigned files. Keep assignments disjoint and prohibit recursive delegation.

Run with PowerShell 7 from the relevant project directory:

```powershell
& "$env:USERPROFILE/.agents/skills/deepseek-delegate/scripts/Invoke-DeepSeek.ps1" -Task "Return edge cases for a function that parses an ISO date. Do not edit files."
```

The runner uses the existing OpenCode account. It tries Flash Fast first and retries once on a CLI failure with Flash. A timeout ends the attempt. If delegation fails, continue locally. Verify returned work independently, including claims and proposed changes.

To inspect model IDs, run `opencode models | Select-String 'opencode-go/deepseek'`. Direct invocation syntax is `opencode run --model opencode-go/deepseek-v4.1-flash-fast "Your task"`.

To explicitly choose standard Flash, run:

```powershell
opencode run --model opencode-go/deepseek-v4.1-flash "Explain how git diff --cached works."
```
