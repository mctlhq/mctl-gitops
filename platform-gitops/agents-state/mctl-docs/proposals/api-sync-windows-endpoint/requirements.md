# Document GET /api/v1/sync-windows

version-status: unverified, see commit SHA (mctl-api release 4.190.0 per inbox; production not checked)

## Context
mctl-api commit 87ee82a ("docs(openapi): describe GET /api/v1/sync-windows") added the endpoint to the served OpenAPI spec (`internal/openapi/openapi.yaml`). The commit message says the endpoint (from mctl-api#1140) was already live but missing from the spec. The REST API page `docs/api/index.md` is not known to list it (the docs tree snapshot is dated 2026-04-27 and may be stale; verify before applying).

The endpoint is admin-only and read-only. It returns the Argo CD sync windows of one AppProject and, optionally, whether a named application may sync now.

## User stories
- AS a platform admin I WANT to read the Argo CD sync windows of a project over REST SO THAT I can tell whether a deploy is blocked by a window.
- AS a developer I WANT the response shape and error codes documented SO THAT I can script against the endpoint without reading the OpenAPI file.

## Acceptance criteria (EARS)
- WHEN a reader opens the REST API page THE SYSTEM SHALL list `GET /api/v1/sync-windows` with its query parameters `project` (required) and `application` (optional).
- THE SYSTEM SHALL state that the endpoint is admin-only and read-only, and that windows are changed only through a GitOps pull request.
- WHEN the reader wants to call the endpoint THEN THE SYSTEM SHALL provide a curl example for both the project-only and the project plus application call.
- THE SYSTEM SHALL document the response fields (`project`, `windows[]`, optional `application`) and the status codes 400, 401, 403, 404, 502, 503 as in the spec.
- THE SYSTEM SHALL state that either read failing fails the whole request.
- WHILE production version of mctl-api is unverified THE SYSTEM SHALL carry a review note in the PR, not in the published page.

## Out of scope
- Any write or modify operation for sync windows (not available through this endpoint).
- A guide on how to author sync windows in GitOps.
- An MCP tool for sync windows (not seen in the commits).
