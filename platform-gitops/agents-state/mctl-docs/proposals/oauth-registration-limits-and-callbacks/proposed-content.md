# Proposed content: oauth-registration-limits-and-callbacks

> **Apply to:** `mctl-docs/docs/security/authentication.md` (UPDATE) and `mctl-docs/docs/mcp/connecting.md` (UPDATE)
> **Source:** mctl-api@6931908, mctl-api@b040e46 (follow-ups listed in design.md)
> **version-status:** mctl-api 4.191.0 bumped in gitops 72be360; MCP surface unverified

---

## 1. docs/security/authentication.md (UPDATE)

Anchor: append as new sections; the exact insertion point is not known because the page body was not read. Place after the existing OAuth / MCP sign-in section. <TODO: confirm insertion point against current page>

**Before:** (no section on registration limits or client callbacks)

**After:**

```md
## Dynamic client registration

MCP clients register themselves with `POST /oauth/register`. To protect the service, registration is limited:

- One public address can create **60 new clients per hour**. After that, the endpoint returns **HTTP 429**. <TODO: confirm with author of 6931908 whether a Retry-After header is sent>
- Repeating a registration that is already stored does not count toward the limit.
- A registration that never completed a token exchange is removed after **24 hours** without being seen. Clients that did complete a token exchange are kept for **90 days**.

If your client is removed, register it again and repeat the sign-in.

## CIMD client callbacks

Clients identified by a client ID metadata document (CIMD) must use a callback URL that belongs to them.

- The callback shared by all Cloudflare accounts is **refused**.
- If you sign in through an MCP portal, use the per-hostname `/servers-callback` of that portal. It is accepted.
- Callback hosts are compared in their ASCII form (as a browser would), and hosts with non-ASCII characters are refused. <TODO: confirm exact wording with author of b8255f2 / a5b2389>
```

## 2. docs/mcp/connecting.md (UPDATE)

Anchor: Troubleshooting section, or end of page if none. <TODO: confirm anchor against current page>

**Before:** (no mention of registration errors)

**After:**

```md
### Registration returns 429

Clients register automatically through `POST /oauth/register`. Each public address may create 60 new clients per hour. If you see HTTP 429, wait and try again; reconnecting an already registered client does not count. See [Dynamic client registration](../security/authentication.md#dynamic-client-registration).
```

---
