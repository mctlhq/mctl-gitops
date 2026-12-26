# Design: api-sync-windows-endpoint

version-status: unverified, see commit SHA

## Source commits
- mctl-api:87ee82a — docs(openapi): describe GET /api/v1/sync-windows (adds the path to `internal/openapi/openapi.yaml` and to `embed_test.go`)

## Current state of documentation
- Existing page: `docs/api/index.md` (REST API). Per the inbox and `context/docs-tree.md` it is not known to list sync-windows. The implementer must open the page and confirm; if the endpoint is already listed, drop this proposal.

## Proposed solution
Add one section "Sync windows" to `docs/api/index.md`, placed with the other read-only admin/deploy endpoints (exact placement: <TODO: confirm with page structure>). Content is in `proposed-content.md`. The shape is copied from the OpenAPI snippet in 87ee82a; nothing is inferred beyond it.

Open points marked in the content:
- The meaning of `kind` values: the spec says only `type: string` (Argo CD uses `allow` / `deny`). <TODO: confirm with author of 87ee82a>
- Auth header format: reuse whatever the page already uses for other endpoints.

## Alternatives
- New standalone page `docs/api/sync-windows.md`: dropped, one endpoint does not justify a page and the sidebar would grow.
- Link only to the served OpenAPI spec: dropped, the reader gets no example.

## Impact
- No sidebar/nav change.
- No diagram needed.
- Applies to the main branch; docs are not versioned.
