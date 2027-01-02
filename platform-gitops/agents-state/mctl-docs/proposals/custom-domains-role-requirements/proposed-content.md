# Proposed content: custom-domains-role-requirements

> **Apply to:** `mctl-docs/docs/guides/domains.md` (UPDATE) and `mctl-docs/docs/security/authorization.md` (UPDATE)
> **Source:** mctl-portal@8e747fe
> **version-status:** unverified, see commit SHA

---

## 1. docs/guides/domains.md (UPDATE)

Anchor: add a new section near the top, after the introduction. <TODO: confirm anchor against current page>

**Before:** (no role information)

**After:**

```md
## Who can change domains

Changing custom domains in the portal depends on your role:

| Action | Viewer | Developer | Owner |
|--------|:------:|:---------:|:-----:|
| View domains | yes | yes | yes |
| Add a domain | no | yes | yes |
| Verify a domain | no | yes | yes |
| Delete a domain | no | no | yes |

If you are a viewer and need a change, ask a developer or owner of your tenant. <TODO: confirm with author of 8e747fe what message a refused user sees>
```

## 2. docs/security/authorization.md (UPDATE)

Anchor: the role matrix table. Add one row, matching the table's existing columns. <TODO: confirm table columns>

**Before:** (no custom domains row)

**After:**

```md
| Custom domains: add / verify | - | yes | yes |
| Custom domains: delete | - | - | yes |
```

(Viewers can read custom domains. Details in [Custom Domains](../guides/domains.md#who-can-change-domains).)

---
