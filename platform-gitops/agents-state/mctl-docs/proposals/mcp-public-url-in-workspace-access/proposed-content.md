# Proposed content: mcp-public-url-in-workspace-access

> **Apply to:** `mctl-docs/docs/mcp/connecting.md` (UPDATE); `docs/getting-started/index.md` only if it quotes an MCP URL
> **Source:** mctl-portal@807fe08
> **version-status:** unverified, see commit SHA

---

Precondition: check the current pages. If they already show `https://api.<platform.domain>/mcp`, only add the note below. If they show an in-cluster Service address (for example `*.svc.cluster.local`), replace it.

**Before:** (any in-cluster or otherwise non-public MCP address) <TODO: confirm current text in connecting.md>

**After:**

```md
The MCP server is reachable at its public URL:

    https://api.<platform.domain>/mcp

On the platform run by mctl.ai this is `https://api.mctl.ai/mcp`. <TODO: confirm with author of 807fe08 that the default platform domain is mctl.ai>

Your workspace access page and the "ready" email show the same URL. If your platform sets a custom MCP URL, those places show the configured value instead.
```

---
