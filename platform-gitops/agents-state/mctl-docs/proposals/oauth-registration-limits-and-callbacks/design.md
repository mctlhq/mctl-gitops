# Design: oauth-registration-limits-and-callbacks

## Source commits
- mctl-api:6931908 - fix(oauth): limit new dynamic clients per hour, drop unused ones after a day
- mctl-api:b040e46 - fix(oauth): refuse Cloudflare's shared callback for CIMD clients
- mctl-api:b8255f2 - refuse non-ASCII callback host
- mctl-api:a5b2389 - compare host in browser ASCII form
- mctl-api:bb18b12, 5666fec, 160faf1, 7ec3259, d5102cf, 829ef78, 43a7578, f5651f0 - counting and registration-metadata bounds (details not read; see TODOs)

Version status: mctl-api 4.191.0 bumped in gitops 72be360; MCP surface not verified with mcp__mctl__ tools. Sibling clones were unavailable to this run, so facts come from the inbox summary only.

## Current state of documentation
- `docs/security/authentication.md` (exists): per the inbox, no mention of registration limits, client retention or CIMD callbacks. Page body not re-read by this run.
- `docs/mcp/connecting.md` (exists): no known mention of 429 on registration.
- mctl-api `docs/federation.md` already holds the source wording (4 lines touched by b040e46).

## Proposed solution
UPDATE `docs/security/authentication.md`: add a "Dynamic client registration" section (limits, retention) and a "CIMD client callbacks" subsection. UPDATE `docs/mcp/connecting.md`: add a short troubleshooting note for 429. See `proposed-content.md`. Reconcile wording with mctl-api `docs/federation.md` before merge.

## Alternatives
- New standalone page `docs/security/oauth-clients.md`: dropped, content is short and belongs with authentication.
- Only a note in connecting.md: dropped, CIMD callback rules are a security topic and would be hidden.

## Impact
- Sidebar/nav: none (existing pages).
- Mermaid: not needed.
- Versioning: applies to mctl-api >= 4.191.0.
