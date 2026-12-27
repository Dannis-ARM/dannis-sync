---
name: opencode-go
description: Use OpenCode Go when asked to call DeepSeek or delegate a task to it.
---

- Use Flash Fast first. If the call fails, retry once with Flash. Avoid repeating completed actions.
- Honor explicit model choices. Stay on `opencode-go/` and report failure if no allowed retry remains.
