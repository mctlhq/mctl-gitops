# Design: tenants-reserved-names

version-status: unverified, see commit SHA

## Source commits
- mctl-api:1e87279 — fix(tenants): reserve the photos namespace name

## Current state of documentation
- Existing page: `docs/guides/tenants.md` (Tenant Management). Not known to list reserved names; the implementer must grep the page for "reserved" first.

## Proposed solution
Add a "Reserved tenant names" section to `docs/guides/tenants.md` near the create-tenant instructions. Content is derived from `reserved_tenant.go` at 1e87279. The list is a point-in-time copy; the section says so.

Open points:
- Whether to publish the full list or only the rules. Proposed: publish it (it is Apache-licensed source and helps users).
- The Argo CD application-name collision rule uses an internal snapshot; the section describes the rule in words only.

## Alternatives
- Link to the source file on GitHub: dropped, list shape is hard to read and the repo may be private.
- Only mention `photos`: dropped, the next reserved name would hit the same problem.

## Impact
- No sidebar change; no diagram.
- Docs are not versioned.
