# Proposed content: oidc-signing-key-rotation

> **Apply to:** `mctl-docs/docs/security/authentication.md` (UPDATE, append new section)
> **Source:** mctl-portal@91e2665
> **version-status:** unverified, see commit SHA

---

## Diff

**Before:** the page has no section on OIDC provider signing keys.

**After (append as a new section):**

```markdown
## OIDC provider signing keys

::: warning Version status
Unverified, see commit SHA (mctl-portal 91e2665).
:::

The portal's OIDC provider persists its signing key. ID tokens survive restarts, and all replicas serve the same JWKS.

| Property | Value |
| --- | --- |
| Rotation interval | 30 days |
| New key published in JWKS before it signs | 15 minutes |
| Predecessor key kept in JWKS after rotation | 2 days |
| Encryption of stored keys | Optional (JWE) |

```mermaid
timeline
  title Key rotation
  T-15 min : New key published in JWKS
  T0 : New key starts signing
  T0 + 2 days : Predecessor removed from JWKS
```

For relying parties: refresh your JWKS cache when you see an unknown `kid`, and keep a cache lifetime well under 15 minutes if you cannot refresh on demand. `<TODO: confirm with author of 91e2665 that this guidance matches the Cache-Control sent on the JWKS endpoint>`

JWE encryption of stored keys: `<TODO: confirm with author of 91e2665: setting name and how to enable>`
```

---
