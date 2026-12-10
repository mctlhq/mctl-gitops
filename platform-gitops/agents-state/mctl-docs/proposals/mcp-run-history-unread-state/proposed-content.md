# Proposed content: mcp-run-history-unread-state

> **Apply to:** `mctl-docs/docs/mcp/tools-reference.md` (UPDATE)
> **Source:** mctl-api@7df87fa, mctl-api@f02ce68, mctl-api@8fe2024
> **version-status:** unverified, see commit SHA

---

`<TODO: implementer to locate the agent-run tool entry; tool name unconfirmed, confirm with author of 7df87fa>`

**Before:** (any text implying run counts are always numeric, if present; not verified)

**After:** add under the affected tool entry:

```markdown
::: tip Unread run history
If mctl cannot read run history from the cluster, the output shows the history as **unread** instead of reporting zero runs. "Unread" means the history could not be retrieved, not that the agent has never run. Retry the call; if it persists, check cluster health. `<TODO: confirm with author of 7df87fa: exact field name/wording and recommended action>`
:::
```

---
