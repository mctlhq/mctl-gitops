# Proposed content: web-retired-platform-pages-links

> **Apply to:** `mctl-docs/docs/platform/overview.md`, `docs/getting-started/index.md`, `docs/reference/faq.md` (UPDATE, audit-driven)
> **Source:** mctl-web@4426386, b5e9955, 567af9f, c585f7f, b1b3e37, d227d56
> **version-status:** mctl-web 7.35.2 in prod (gitops bump 8049837)

---

Page bodies were not available, so this is a rule set plus audit commands rather than a text diff.

## Audit commands (run from the mctl-docs repo root)

```bash
grep -rnE "mctl\.ai/(platform|approach)" docs
grep -rn "jb\.mctl\.ai" docs
grep -rnEi "platform offer|our approach" docs
grep -rnE "mctl\.ai/(contact|privacy|setup)" docs
```

## Replacement rules

| Found | Action |
| --- | --- |
| Link to `https://mctl.ai/platform` | Replace with the relevant docs page (e.g. `/platform/overview`) or `https://mctl.ai`. |
| Link to `https://mctl.ai/approach` | Replace with the relevant docs page or remove the link. |
| Text describing the platform offer | Remove; the offer was dropped (c585f7f or sibling). `<TODO: confirm exact commit with author>` |
| `jb.mctl.ai` | Change to `jf.mctl.ai` (b1b3e37). |
| Contact / setup / privacy links | Verify against current mctl.ai URLs `<TODO: confirm with author of d227d56>`. |
| Invited-user sign-in described via the Platform page | Verify against 29b1753 / 6ad5f3f (OIDC); remove if tied to the retired page. |

## Example edit

```diff
-See [our approach](https://mctl.ai/approach) for details.
+See the [platform overview](/platform/overview) for details.
```

---
