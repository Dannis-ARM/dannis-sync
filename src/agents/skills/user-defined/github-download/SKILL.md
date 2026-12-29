---
name: github-download
description: Download GitHub repositories, releases, assets, and raw files reliably.
---

# GitHub Download

- Prefer direct URLs for public downloads; avoid unnecessary API calls.
- Prefer authenticated `gh` for discovery and authenticated access.
- Use resumable downloads for large assets and interrupted transfers.
- Respect rate limits and retry transient failures with exponential backoff.
- Verify official checksums when available.
- Reuse verified local artifacts.
- Never expose tokens or use unverified mirrors.
