---
name: opencode-delegate
description: Delegate independent engineering work to DeepSeek via OpenCode when a separate review, investigation, test draft, translation, or repetitive change would materially help.
---

# DeepSeek delegation

Use for well-scoped work with clear acceptance criteria. Skip routine questions and small edits. Codex owns the plan, architecture, security decisions, integration and final verification.

Provide only authorized, non-sensitive context. Omit credentials and restricted code. Keep assignments independent and prohibit recursive delegation. Ask for findings or a patch in the response. Codex verifies and applies any changes within the assigned scope.

Run the OpenCode CLI directly in a dedicated PowerShell invocation from the relevant project directory:

```powershell
$env:OPENCODE_CONFIG_CONTENT = '{"permission":{"*":"deny"}}'
opencode run --standalone --model opencode-go/deepseek-v4.1-flash-fast "Return edge cases for an ISO date parser. Do not use tools or edit files."
```

Use a 120-second deadline per invocation and stop the process if exceeded. For a CLI failure, retry once with `opencode-go/deepseek-v4.1-flash` unless a model was explicitly requested. After a timeout or exhausted retry, continue locally. Use the existing OpenCode account and verify results independently.

Check model IDs with `opencode models | Select-String 'opencode-go/deepseek'`.
