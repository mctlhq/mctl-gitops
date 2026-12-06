# Proposed content: glovo-access-consent-flow

> **Apply to:** `mctl-docs/docs/security/authentication.md` (UPDATE)
> **Source:** mctl-api@a550584, 831f7a5, 4d3b8bb, 1a9e4e8, a4fe513, 2d67008; mctl-web@a72dba5, 4954320, b6b93cc
> **version-status:** unverified, see commit SHA
> **Status:** needs author clarification (public-facing vs tenant-specific) before applying

---

**Before:** (no Glovo section)

**After:** append a new section `<TODO: choose placement after re-reading the page>`:

```markdown
## Glovo access and consent

`<TODO: confirm with author of a550584 whether this section is public-facing or tenant-specific>`

- **Sign-in:** Glovo resources require signing in with Google. Other sign-in methods are not accepted for this flow.
- **Consent:** access requires consent version `c2-link-v3`. If you previously gave an older consent, you are asked to renew it. `<TODO: confirm with author of 831f7a5: renewal steps and any expiry period>`
- **Not yet approved:** if you sign in without approval, you are shown guidance on where to request access. `<TODO: confirm with author of 4d3b8bb: access page location>`
- **Withdrawing consent:** withdrawal asks you to confirm before it takes effect. `<TODO: confirm with author of a4fe513/2d67008: effect of withdrawal on existing access>`
- **Emails:** approval, refusal and expiry emails link to the access page. `<TODO: confirm with author of a72dba5/4954320: access page URL>`
```

---
