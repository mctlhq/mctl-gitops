# Proposed content: auth-github-bearer-deprecation

> **Apply to:** `mctl-docs/docs/security/authentication.md` (UPDATE)
> **Source:** mctl-api@dc8f2ca, mctl-api@c37fe96
> **version-status:** unverified, see commit SHA

---

The current page body was not available to the spec-writer. Insert the "after" block as a new section (suggested after the list of supported auth methods) and remove any text recommending a PAT as bearer.

### Before (to locate and remove or rewrite)

```markdown
<any passage describing a GitHub personal access token as a valid bearer credential>
```

### After (new section)

```markdown
## GitHub tokens as bearer (deprecated)

::: danger Raw GitHub tokens are refused for platform admins
Sending a raw GitHub personal access token as the bearer credential is **refused for platform admins by default**.
:::

For callers who are not platform admins, a raw GitHub token still works for now, but it is **deprecated** and will stop being accepted ([mctlhq/mctl-api#525](https://github.com/mctlhq/mctl-api/issues/525)).

Use one of the supported paths instead:

- `mctl auth login`
- OAuth through [mctl.ai/mcp](https://mctl.ai/mcp)

### Operator setting: `GITHUB_BEARER_MODE`

The behaviour is controlled by the `GITHUB_BEARER_MODE` environment variable of mctl-api.

| Value | Behaviour |
| --- | --- |
| `deny-admin` (default) | Refuses raw GitHub tokens for platform admins. Other callers still work (deprecated). |
| `deny` | `<TODO: confirm with author of dc8f2ca>` |
| `observe` | `<TODO: confirm with author of dc8f2ca>` |
```

### Follow-up in `docs/mcp/connecting.md` (only if it mentions PATs)

Replace PAT-as-bearer instructions with `mctl auth login` or the OAuth flow, and link to the section above (`/security/authentication#github-tokens-as-bearer-deprecated`).

---
