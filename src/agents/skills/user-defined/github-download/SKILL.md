---
name: github-download
description: Use when downloading or accessing GitHub resources.
---

# GitHub Download

- Prefer authenticated `gh` over `curl`, `wget`, and anonymous API requests.
- Fall back to direct URLs when `gh` is unsuitable.
- Avoid redundant downloads and API calls.
- Respect rate limits and retry with exponential backoff.
- Never expose tokens or use untrusted mirrors.
