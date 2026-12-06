# Proposed content: mcp-oauth-client-support

> **Apply to:** `mctl-docs/docs/mcp/connecting.md` (UPDATE)
> **Source:** mctl-gitops@391d716, mctl-gitops@9517826, mctl-api@525e271
> **version-status:** unverified, see commit SHA

---

Add the following section to `docs/mcp/connecting.md`. `<TODO: implementer to choose the insertion point after re-reading the current page; suggested: after the generic OAuth connection steps.>`

**Before:** (no section on supported OAuth clients)

**After:**

```markdown
## Supported OAuth clients

In addition to the clients described above, the following clients can authenticate to the mctl MCP server with OAuth:

| Client | Notes |
|--------|-------|
| opencode.ai | Admitted as an OAuth client. `<TODO: confirm with author of 391d716: connection steps / config snippet>` |
| Grok connector | The OAuth callback is allowed by mctl-api. `<TODO: confirm with author of 525e271: callback URL and setup steps>` |

::: info
OAuth client hosts are restricted. A client whose host is not on the allow-list may be refused during sign-in. `<TODO: confirm with author of 9517826: exact rule and how to request a new client>`
:::
```

---
