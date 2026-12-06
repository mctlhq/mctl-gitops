# Design: issue-1231-feat-agent-connect-m2-share-a-selected-c

Status note: per the owner decision of 2026-12-03, this coordination proposal is
a reference and is not to be approved. Implementation runs as one DevLoop per
slice (S0-A..S0-D, M2-1..M2-6b), each with the frozen contract in its issue body.
This design shows how that contract maps onto the code at baseline `115b854`.

## Current state

Baseline: the clone HEAD is `115b854` (Merge PR #1256), the same as the
contract's pinned baseline. M1 collaboration is implemented in `internal/collab`
(about 2850 lines). Each contract C0 fact was re-checked in the clone:

- Access decision: `internal/collab/access.go:45` opens a `RepeatableRead`/`ReadOnly`
  transaction and checks project, active membership, archive and grant (state,
  `expires_at`). It commits, and only after that reads the owner role through
  `s.roles.MemberRolesForPrincipal` (`access.go:95-111`). The owner always gets
  `ReasonNotMember` (`access.go:77-79`). It is a point-in-time decision with no lock held.
- Operation allowlist: a process-global `allowedOperations` map holding only
  `OperationQuery = "agent.context.query"` (`internal/collab/types.go:57-66`).
  `RequestGrant` checks it (`grants.go:62`) and `Access` checks it (`access.go:37`).
  `ConfirmGrant` (`grants.go:155`ff) does not.
- Locking: `withProjectTx` takes `SELECT ... FROM collab_projects WHERE id=$1 FOR UPDATE`
  (`store.go:118-135`). `defaultTimeout = 5 * time.Second` (`store.go:33`).
  Project creation uses an owner advisory lock (`store.go:110-116`).
- Revision rule: `doc.go:32-35` bumps `authority_revision` only on grant revoke,
  member remove/leave, invitation revoke and archive. `docs/collaboration.md:155-158`
  wrongly says the owner losing the role also changes it. S0-A fixes the doc.
- Schema: `NewStore` (`store.go:57-70`) runs `ensureSchema` before applying
  options. `schema.go` creates five tables: `collab_projects`, `collab_invitations`,
  `collab_memberships`, `collab_grants`, `collab_events`.
- Errors: `internal/collab/errors.go` declares M1 sentinels only. None of
  `ErrBusy`, `ErrSnapshot*`, `ErrDigestMismatch`, `ErrUnsafePath`,
  `ErrProhibitedContent` exist yet. HTTP mapping: `collabErrorCode`
  (`internal/api/handlers_collab.go:192`).
- REST: `collabRoutes` registers 14 routes (`handlers_collab.go:262-275`). The body
  limit is `collabBodyLimit` through `http.MaxBytesReader` (`handlers_collab.go:371`).
  The route-count pin is `len(routes) != 14` (`handlers_collab_test.go:810`).
- MCP: `internal/mcp/collab.go:55-65` lists the 11 base tools with route classes
  (`collabClassRead/Request/Deescalate`). decide_url checks are hard-coded for
  invitation and grant (`collab.go:152-202`). `NewConnectMCPServer` adds
  `collabTools()` at construction (`internal/mcp/connect.go:61-64`). The
  streamable handler is built in `NewConnectStreamableHTTPHandler` (`connect.go:69-83`).
  `connectCall` re-marshals the arguments and reads at most 4 MiB through
  `io.LimitReader` (`connect.go:107-133`), which silently truncates. The loopback
  client timeout is 30s (`internal/mcp/server.go:95-100`). The Connect router
  timeout is 30s (`internal/api/connect_host.go:125`).
- Tool naming pin: `internal/mcp/annotations_test.go:249` requires `_collab_` in
  every collab tool name.
- Wiring: `cmd/api/main.go:1479-1506` builds the collab store
  (`collab.NewStore(..., collab.WithOwnerRoleReader(gitReader))`) and passes
  `mcpSrv.NewConnectStreamableHTTPHandler()` into `configureConnect` at `:1506`.
  Decide pages are computed later, at `:1569` (`collabPagesOptions`). So the
  registry is fixed before page readiness is known.
- Decide pages: `internal/api/collab_decide_page.go` knows two kinds,
  `collabKindInvitation` and `collabKindGrant` (`:102-103`), with two-way branches.
- Shared helpers: `internal/jcs` (`Canonicalize` at `jcs.go:87`, `Precheck` at `:64`)
  and `internal/secretscan` (`Scan` at `secretscan.go:53`). `auth.ConnectHost`
  and `auth.ConnectBaseURL` are in `internal/auth/connect.go:30-32`.
- Golden vector: reproduced locally with `sha256sum`. The content digest is
  `56ff3a76...416f`, `source_id` is `src_db837eec4bf9b1c360d4a56c12cd6ca0`, and
  SHA-256 of the given canonical manifest is `cf735e9f...d7b3`. All match C4.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/bootstrap/templates/mctl-platform/mctl-api.yaml`: `replicaCount: 2`
  (`:34`), `COLLAB_ENABLED: "true"` (`:481`), `COLLAB_UI_ENABLED: "true"` (`:482`),
  `COLLAB_DB_URL` on `mctl_collab` with `pool_max_conns=4` (`:495`). No
  `COLLAB_SNAPSHOTS_ENABLED` key yet. The issue's line numbers are off by one
  (drift only).
- `$MCTL_GITOPS_ROOT/services/`: mctl-api is not a tenant service there (tenants
  admins, karabu, labs, namax66, redloop). Its config lives in `bootstrap/` as above.
- `gh issue view 1231 --comments`: read the slice texts (S0-A..M2-G, waves, file
  ownership, gates) used below.
- mctl MCP tools: not used. The gitops file above was enough for the configuration
  facts this design needs. Runtime state (pods, logs) was not observed, and nothing
  here depends on it.

## Proposed solution

Implement the frozen contract in disjoint slices. Each slice owns files so that
parallel worktrees do not collide. Summary per layer:

### 1. Store foundations (S0-A, `internal/collab`)
- `snapshot_types.go` / `request_types.go`: C16 types and interfaces
  (`SnapshotService`, `PublicationService`, plus the M3 ones as declarations) and
  the C11 constants.
- `errors.go`: every C14 error, plus `DeniedError{Reason}` and
  `ContentError{Index, Rule}`. Rows in `collabErrorCode` and in the error-map test.
- The operation allowlist becomes a Store field (default: query only).
  `EnableAskOperation()` turns on ask. `RequestGrant`, `ConfirmGrant`, `Access` and
  `accessInTx` check it; `RevokeGrant` never does.
- `fence.go`: `withFence(ctx, projectID, class, fn)`, READ COMMITTED, with the first
  statement taking the project row `FOR UPDATE`.
  - Bounded class: a per-project slot and a global slot `max(1, MaxConns-2)` per
    replica (2 at the deployed `pool_max_conns=4`), a 2s total wait, `SET LOCAL lock_timeout='1500ms'`, and
    `ErrBusy`.
  - De-escalation class: no slot, no timeout. This keeps the two remaining
    connections available to revoke and unshare.
  - Also in `fence.go`: `accessInTx` (same reasons and order as `Access`; the
    evaluation code is shared), `requireGrantInTx`, `requireOwnerInTx`, and
    `fenceHook` for deterministic race tests.
- `gate.go`: `SnapshotGate` with a fail-closed default (`ErrSnapshotUnavailable`).
- `store.go`: options are applied BEFORE `ensureSchema` (fixing the order at
  `store.go:57-70`). The feature DDL (`schema_snapshot.go`) runs in the same
  locked transaction only under `WithSnapshots()`.
- `snapshot_hooks.go`: no-op `snapshotEnded`. `ids.go`: `csn_` and `creq_`.

### 2. Transport and composition seams (S0-B)
- `api.Options.CollabSnapshots` and `mountSnapshots` (stub). Per-feature route
  lists and pins.
- MCP: `collabRouteFor` also searches `collabSnapshotRoutes`.
  `Server.EnableConnectSnapshots()` panics if the registry has already been built.
  decide_url validation becomes table-driven, adding
  `/collab/publications/csn_...`.
- `connectCall` changes: its own 20s deadline, so the transport times out before
  the 30s server timeouts. It reads `limit+1` bytes; overflow is
  `collab_response_too_large` and a deadline is `collab_transport_timeout`.
  Truncated success is never returned.
- Connect `/mcp` POST wrapper (`connect_host.go`): `MaxBytesReader` at 2 MiB,
  answering 413 itself. Then `jcs.Canonicalize(raw)` with the result discarded:
  this refuses invalid UTF-8 and lone surrogates that mcp-go's `encoding/json`
  would otherwise turn into U+FFFD. Then the buffered bytes are handed to mcp-go.

### 3. Decide-page refactor (S0-C)
- A generic `collabPageKind`/`collabPageRecord` replaces the invitation/grant
  two-way branches. Invitation and grant shown digests stay byte-identical.
- The block builder renders invisible or deceptive code points as `<mark>U+XXXX</mark>`.
  It adds an extra newline after `<pre>`. New kinds take their digest over
  {View, Lines, Blocks}.

### 4. Pure content functions (S0-D)
- `digest.go`: `ContentSHA256`, `LineCount`, `SourceID`, `ManifestDigest`
  (C4, golden vector), `NewSalt`, `ReplyDigest`.
- `paths.go`: the C6 path, section and revision rules.
- `screen.go`: `secretscan.Scan` plus the collab profile; it returns only the
  rule name.
- `validate_snapshot.go`: counts, sizes, enums, duplicates, audience.

### 5. Snapshot store (M2-1, M2-2)
- Schema in `schema_snapshot.go` (append-only once merged):
  - `collab_snapshots(id, project_id, created_by, idempotency_key, request_digest, state CHECK IN (staged,published,superseded,unshared,discarded), version NULL, base_version, salt, manifest_digest, audience JSONB [{prn, invitation_id}], retain_days, stage_expires_at, published_at, retain_until, ended_at, created_at)`
  - Constraints: UNIQUE(created_by, idempotency_key), UNIQUE(project_id, version),
    and a partial unique index on (project_id) WHERE state='published'.
  - `collab_snapshot_documents(snapshot_id, source_id, path, section, revision, kind, classification, size, lines, content_sha256, content BYTEA, PRIMARY KEY(snapshot_id, source_id))`.
    Rows are insert-only; the only later write is DELETE.
- `StageSnapshot` runs under a bounded fence with the owner path and role check,
  active audience members (recording `invitation_id`), quotas and idempotency.
- `PublishSnapshot`: the C7 step 4 checks. On success it supersedes the previous
  row, deletes its documents, calls `snapshotEnded`, sets version =
  COALESCE(MAX,0)+1, and appends an event without content.
- `DiscardSnapshot` and `UnshareProject` use the de-escalation fence. They are
  allowed on archived projects and without the owner role.
- Reads: `currentForReader(tx, p, reader, now)` is the single readability
  predicate (state, retention, audience, membership `invitation_id`). M3's gate
  reuses it.
  - `ListSnapshots` prefilters without a lock, then runs one bounded fence per
    candidate. It caps at 50 with `Truncated`, and any failure fails the call.
  - `SearchSnapshot` does a case-insensitive substring search over the current
    version. The bytes are read inside the fence; digests are verified and
    snippets (at most 500 B, at most 20 matches) built after commit.
  - `ReadSource` reads by pinned snapshot id and line range, with the digest
    recomputed.
- `PurgeSnapshotContent` takes a fence per project. If `to_regclass` is NULL
  there is no work.

### 6. Surfaces (M2-3, M2-4, M2-5)
- REST, six routes under `/api/v1/collab` (C12):
  - `POST /projects/{id}/snapshots`
  - `GET /snapshots`
  - `GET /projects/{id}/snapshot`
  - `POST /projects/{id}/snapshot/search`
  - `GET /projects/{id}/snapshots/{snapshot_id}/sources/{source_id}`
  - `DELETE /projects/{id}/snapshot`

  The stage body is capped at 2 MiB; stage and search bodies get the raw `jcs`
  check. Audit rows hold ids and counts only. OpenAPI blocks are added.
- Publication page kind: `/collab/publications/{csn_}`, owner only, buttons
  `publish`/`discard`. Apply calls `PublishSnapshot` with the shown manifest
  digest.
- MCP, six tools:
  - `mctl_stage_collab_snapshot` (request class, decide_url required)
  - `mctl_list_collab_snapshots`
  - `mctl_get_collab_snapshot`
  - `mctl_search_collab_snapshot`
  - `mctl_read_collab_source`
  - `mctl_unshare_collab_snapshot` (de-escalate class)

  Tool descriptions carry the selected-content-only, untrusted-data, provenance
  and no-recall wording.

### 7. Wiring, purge and end-to-end (M2-6a, M2-6b)
- `COLLAB_SNAPSHOTS_ENABLED` is parsed as exact `"true"`.
- `cmd/api` gets one seam with this order: flags, `NewStore(WithSnapshots())`,
  `deriveConnectReady`, page options, mount decision, then the Enable* calls, and
  only then `NewConnectStreamableHTTPHandler`. This reorders the current
  `main.go:1506` / `:1569` sequence.
- An hourly purge goroutine starts whenever the collab store exists.
- Helm default `"false"`.
- Real-Postgres end-to-end test through MCP, the page (fake OIDC) and REST.
- `docs/collaboration.md` updated with tools, limits, the C8 guarantee and the
  rollback rules.

Why this way: it reuses the existing `mctl_collab` database, grants, project lock,
Connect OAuth audience, decide pages, audit, `jcs` and `secretscan`. The project
row is the one place where release and revocation serialize. That gives the
"no release after revoke returned" guarantee without a new database, which the
contract rejects because it would break the one-lock fence.

## Alternatives

1. Reuse WorkItems/intents/context snapshots for shared content (C0.1).
   Dropped. WorkItem visibility is only `private` or `tenant`, so sharing would
   mean tenant-wide access. Context snapshots are insert-only with no delete,
   which rules out unshare. They also live in another database, which breaks the
   single-lock fence.
2. Authorize reads with `Access` plus an `authority_revision` comparison (the
   current doc wording). Dropped. `Access` is lockless and commits before the
   role check. The revision is not bumped on expiry or role loss, so a revoke can
   race a read. Contract C8 requires re-evaluation under the row lock (`withFence`).
3. Let an MCP tool publish after the model confirms with the user. Dropped. A
   bearer token cannot prove a human decided, and the issue forbids
   model-created grants. Publication happens only on the trusted page, after a
   fresh sign-in, over the exact bytes shown.
4. Embedding or vector search. Dropped for M2. Bounded substring search over at
   most 256 KiB per snapshot is enough, and the issue forbids new LLM, vector DB
   or service.

## Platform impact

- Migrations: two new tables in `mctl_collab`, created only when
  `WithSnapshots()` is set. There is no change to M1 tables. Once merged, schema
  changes are append-only (`ADD COLUMN IF NOT EXISTS`). An upgrade test applies
  the prior DDL and then `ensureSchema`, so it is safe beside an old replica
  during a rollout of 2 replicas.
- Backward compatibility: with the flag off, the surface is 11 tools, 14 routes
  and five tables, unchanged. S0-B deliberately hardens the existing M1 Connect
  surface: the `/mcp` 2 MiB cap with raw UTF-8 checking, and loopback overflow and
  timeout as errors. The PR must say so.
- Resources: content at most 256 KiB per snapshot, at most 3 live stages per
  project, purged after at most 30 days. The fence slots bound pool use at
  `pool_max_conns=4` (deployed), so revoke and unshare always find a connection.
  The hourly purge is cheap.
- Risks and mitigations:
  - Content leaking through metadata or logs: redaction rules (C15), sentinel
    tests, errors without content.
  - Preview spoofing via bidi or zero-width characters: marked rendering, with a
    digest over the rendered blocks.
  - Prompt injection in shared content: `content_is_untrusted_data`, returned
    verbatim, and the server executes nothing.
  - Revoke racing a read: the same row lock, plus deterministic `fenceHook` race
    tests in both orders.
  - Pool exhaustion: bounded slots and `ErrBusy`.
  - Codex argument size: the probe gate before M2-1 and M2-5.
  - Already-delivered content cannot be recalled: stated on the page and in tool
    descriptions.
- Rollback: set `COLLAB_SNAPSHOTS_ENABLED` to `"false"` and bump the
  ROLLOUT_MARKER. Surfaces vanish and purge continues. See tasks.md.
