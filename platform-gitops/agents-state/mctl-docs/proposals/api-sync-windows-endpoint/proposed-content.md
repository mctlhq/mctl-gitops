# Proposed content: api-sync-windows-endpoint

> **Apply to:** `mctl-docs/docs/api/index.md` (UPDATE, add a new section)
> **Source:** mctl-api@87ee82a
> **version-status:** unverified, see commit SHA

---

## Before

(The page has no section for sync windows. Verify first.)

## After (add as a new section)

```markdown
## Sync windows

### GET /api/v1/sync-windows

Read the Argo CD sync windows of one AppProject. The endpoint is **admin-only** and **read-only**. Windows are changed only through a GitOps pull request.

The response contains the windows configured in the project (`spec.syncWindows`). If you name an application, it also tells you whether that application may sync right now. If either read fails, the whole request fails.

**Query parameters**

| Name | Required | Description |
|---|---|---|
| `project` | yes | Argo CD AppProject name |
| `application` | no | Application name; adds an `application` object to the response |

**Example**

```bash
curl -s -H "Authorization: Bearer $MCTL_TOKEN" \
  "https://api.mctl.ai/api/v1/sync-windows?project=<project>&application=<application>" | jq .
```

**Response (200)**

| Field | Type | Notes |
|---|---|---|
| `project` | string | Echo of the project |
| `windows` | array | Empty when the project has no windows |
| `windows[].kind` | string | <TODO: confirm with author of 87ee82a, allowed values> |
| `windows[].schedule` | string | |
| `windows[].duration` | string | |
| `windows[].timeZone` | string | optional |
| `windows[].applications`, `.namespaces`, `.clusters` | string array | optional selectors |
| `windows[].manualSync` | boolean | |
| `windows[].andOperator` | boolean | optional |
| `windows[].description` | string | optional |
| `application` | object | Present only when `application` is given |
| `application.name` | string | |
| `application.canSync` | boolean | Whether the application may sync now |
| `application.activeWindows` | array or null | Items have `kind`, `schedule`, `duration`, `manualSync` |
| `application.assignedWindows` | array or null | Same item shape |

**Errors**

| Status | Meaning |
|---|---|
| 400 | `project` is missing |
| 401 | Authentication required |
| 403 | Caller is not an admin |
| 404 | Project or application not found |
| 502 | Argo CD refused or failed the read |
| 503 | The Argo CD sync windows reader is not configured |
```

---
