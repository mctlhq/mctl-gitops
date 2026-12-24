# Proposed content: allowlist-grants-requirements

> **Apply to:** `mctl-docs/docs/security/authorization.md` (UPDATE, append new section)
> **Source:** mctl-api@d28a888, mctl-api@43503d2
> **version-status:** unverified, see commit SHA

---

## Diff

**Before:** the page has no allowlist section.

**After (append at the end of the page, before any "See also" section):**

```markdown
## Portal allowlist grants

::: warning Version status
Unverified, see commit SHA (mctl-api d28a888, 43503d2).
:::

### Separate pull-request token required

Allowlist grants (portal allowlist apply) need their own mctl-api pull-request token file. Without it, allowlist grants stay off. Operators and deployers must configure it.
`<TODO: confirm with author of d28a888: flag / env var name, and whether this reuses any existing token>`

### Checks before an approved grant is dispatched

An approved grant is dispatched only if `sources.json` and `baseline.json` on gitops `main` match.

- If the check refuses, the grant **stays approved**. It is not rejected.
- The response names the gitops commit that was checked.

```mermaid
flowchart TD
  A[Grant approved] --> B{sources.json and baseline.json on gitops main match?}
  B -- yes --> C[Dispatch]
  B -- no --> D[Refuse, grant stays approved, response names checked gitops commit]
```

`<TODO: confirm with author of 43503d2: how an operator resolves a refusal and whether dispatch is retried automatically>`
```

---
