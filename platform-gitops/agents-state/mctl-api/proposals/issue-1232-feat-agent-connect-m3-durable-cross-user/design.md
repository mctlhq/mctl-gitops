# Design: issue-1232-feat-agent-connect-m3-durable-cross-user

## Current state

Repository at `115b854` (the contract baseline). There is no snapshot or request code yet; M3 builds on M1
(merged) and on M2 plus S0 seams (not yet merged).

- `internal/collab/access.go` `Access`: a REPEATABLE READ READ ONLY transaction reads project, membership and
  grant; the owner role is read after commit through `OwnerRoleReader` and `operations.EffectiveTenantRole`.
  The owner is always refused (`ReasonNotMember`). It is a point-in-time decision, not a fence, so M3 cannot
  use it to guard a release.
- `internal/collab/types.go`: only `OperationQuery = "agent.context.query"` in a package-global
  `allowedOperations` map; `IsAllowedOperation` is the check. The closed `Reason` set is defined here.
- `internal/collab/grants.go` `ConfirmGrant` (approx. lines 153-207) activates a grant under `withProjectTx` but
  checks no operation; any operation string requested via `mctl_request_collab_grant` could be confirmed.
- `internal/collab/store.go`: `Store{pool, roles, clock, timeout}`, 5 s `defaultTimeout`; `NewStore` runs
  `ensureSchema` before applying options; `withProjectTx` takes `collab_projects ... FOR UPDATE`;
  `withOwnerTx` uses `pg_advisory_xact_lock(hashtextextended('collab_owner:'||$1,0))`, the pattern the ask
  principal locks reuse.
- `internal/collab/schema.go`: `collab_projects` (with `authority_revision`), `collab_invitations`,
  `collab_memberships` (`invitation_id`), `collab_grants` (one live per project/grantee/operation),
  `collab_events` (`detail JSONB`). DDL is `CREATE ... IF NOT EXISTS` under a schema advisory lock.
- `internal/collab/doc.go`: revision is bumped only by grant revoke, member remove/leave, invitation revoke,
  archive; lock order is one project row then child rows.
- `internal/collab/errors.go`: typed refusals (`ErrInvalid`, `ErrNotFound`, `ErrStateConflict`,
  `ErrIdempotencyConflict`, `ErrOwnerRoleUnavailable`, ...); none of the M3 errors exist.
- `internal/api/handlers_collab.go`: `decideCollabCaller` (line 81) and `collabErrorCode` (line 192) map store
  errors to status/code; `internal/api/collab_decide_page.go` serves trusted decide pages (fresh ZITADEL
  sign-in) for invitations and grants.
- `internal/mcp/connect.go`: `NewConnectMCPServer` registers `s.collabTools()` plus `connectExtraTools` with
  `connectAudienceMiddleware` outermost; `connectCall` loops back to the REST API. `internal/mcp/collab.go`
  defines the 11 base `mctl_*_collab_*` tools via `collabRouteFor`.
- `cmd/api/main.go` lines 1479-1571: `collab.NewStore(..., collab.WithOwnerRoleReader(gitReader))` when
  `COLLAB_ENABLED`; Connect is built before `collabPagesOptions` is computed (line 1569), which is why S0
  introduces one ordered wiring seam.
- Reuse audit (C0.1, confirmed by the files named there): WorkItems/intents are private-or-tenant visibility only,
  execution requests are claimable only by the direct service principal, and work items live in a different
  database. None fits a scoped cross-principal channel inside the one-project-lock fence; only the claim
  fence / lease / idempotency patterns are reused.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/bootstrap/templates/mctl-platform/mctl-api.yaml`: `replicaCount: 2` (line 34),
  `TENANT_AUTHZ_MODE: "principal"` (line 163), `COLLAB_ENABLED: "true"` and `COLLAB_UI_ENABLED: "true"`
  (lines 481-482), collab DB `mctl_collab` with `pool_max_conns=4` (comment near line 491). No
  `COLLAB_SNAPSHOTS_ENABLED` or `COLLAB_INBOX_ENABLED` key exists, so both new flags fall to the chart default
  `"false"` once added.
- `$MCTL_GITOPS_ROOT/services/` contains tenant services only (admins, karabu, labs, namax66, redloop); mctl-api is
  deployed from the bootstrap template above, not from `services/`.
- mctl MCP tools were not called; the gitops file was sufficient for the facts used. The pilot tenant named in
  the owner decisions does not exist in gitops yet (not observed; it is M4 work).

## Proposed solution

All code lives in `internal/collab` (store), `internal/api` (REST + reply decide page) and `internal/mcp`
(Connect tools), behind `COLLAB_INBOX_ENABLED`, mounted only when snapshots are mounted. No new service,
database, broker or worker.

### Storage (`internal/collab/schema_inbox.go`, DDL applied only with `WithInbox()`)

`collab_requests`:
`id TEXT PK ('creq_'+ULID)`, `project_id REFERENCES collab_projects`, `sender_principal`,
`recipient_principal`, `ask_grant_id`, `query_grant_id`, `authority_revision BIGINT`, `snapshot_id`,
`snapshot_version`, `manifest_digest`, `hop SMALLINT CHECK (hop BETWEEN 1 AND 2)`, `state CHECK IN
('pending','claimed','running','awaiting_approval','completed','refused','cancelled','authority_lost')`,
`reason`, `claim_fence BIGINT DEFAULT 0`, `claim_key`, `lease_expires_at`, `deadline`, `created_at`,
`recipient_listed_at`, `claimed_at`, `started_at`, `ended_at`, `question BYTEA`, `draft_outcome`,
`draft_text BYTEA`, `draft_citations JSONB`, `reply_digest`, `approved_at`, `content_purged_at`,
`idempotency_key`, `request_digest`, `UNIQUE (sender_principal, idempotency_key)`.
Indexes: `(recipient_principal, state)` for inbox and hop computation, `(project_id, state)` for quotas,
`(snapshot_id) WHERE state NOT IN terminal` for `snapshotEnded`, `(ended_at)` for purge. Content columns are
nulled, never the row, so ids/state/digests remain as tombstones.

### Store (`internal/collab/requests.go`, `requests_fence.go`, `replies.go`, `purge_requests.go`)

Implements `InboxService`, `ReplyApprovalService` and `PurgeRequestContent` exactly as C16.

- Predicate R (`checkR(ctx, tx, p, req, now)`): `accessInTx` for ask and query with the recorded grant ids,
  equal `authority_revision`, `SnapshotGate.CheckForReader` with the pinned ref, owner == recorded recipient.
  Definitive failure -> `voidRequest` (state `authority_lost`, content nulled, event) and commit, then answer;
  any other error (role unavailable, snapshot unavailable, DB) -> rollback, 503, nothing changes.
- `effectiveState(req, now)` is one pure function implementing the C9 derivation table; every transition calls
  it after the lock. Unit-tested as a table without Postgres.
- Ask uses `withAskFence`: sorted `pg_advisory_xact_lock(hashtextextended('collab_ask:'||prn,0))` for sender and
  recipient, then the project row. Hop = 1 + max hop of effectively non-terminal requests (any project, matching
  revision) whose recipient is the new sender; > 2 refused. Quotas re-run R on the sender's open requests first.
- Claim/Start/StageReply implement the lease and fence table (claim lease min(now+15m, deadline), running lease
  min(now+60m, deadline)). StageReply verifies citations with `SnapshotGate.VerifyCitations`, screens text,
  computes the reply digest over JCS `mctl.collab.reply.v1`.
- ApproveReply/RejectReply run under the bounded and de-escalation fence classes respectively and compare the
  digest the page showed.
- `snapshotEnded` (S0 no-op hook in `snapshot_hooks.go`) is filled in by M3-1: void every non-terminal or
  completed request pinned to the ended snapshot in the caller's transaction.
- `EnableAskOperation()` adds `OperationAsk` to the store-owned allowed set (moved from the package global by
  S0); called by the wiring seam only when the inbox is mounted.

### REST (`internal/api/handlers_collab_inbox.go`)

Eight routes under `/api/v1/collab` (C12): `POST /projects/{id}/requests`, `GET /requests/{id}`, `GET /inbox`,
`POST /requests/{id}/claim|start|reply|refuse`, `DELETE /requests/{id}`. Bodies read through
`http.MaxBytesReader` (reply 256 KiB, others 64 KiB), `jcs.Canonicalize(raw)` precheck, then decode.
`decideCollabCaller(..., write=true)` for all mutations and inbox. `collabErrorCode` gains the C14 M3 rows
(`ErrRequestNotFound` 404, `ErrRequestClaimed`/`ErrStaleFence`/`ErrRequestClosed`/`ErrAuthorityLost`/
`ErrHopLimit` 409, `ErrCitationInvalid` 422, `ErrLimitRequests` 429). `auditCollab` row per call, metadata only.

### Reply decide page (`internal/api/collab_reply_page.go`)

New page kind `replies` on `connect.mctl.ai/collab/replies/{creq_}`, reusing the trusted page shell
(fresh sign-in, one-time CSRF) of `collab_decide_page.go`. Only the recipient may open it; others get the
byte-identical not-found page. Rendering applies C7 fidelity (escaped `<pre>`, `<mark>U+XXXX</mark>` for
controls/Cf/U+2028/2029, per-block count) to question and reply; the shown digest covers the rendered view.
Buttons approve/reject only.

### MCP (`internal/mcp/collab_inbox.go`)

Eight Connect tools appended via `connectExtraTools` only when the inbox is mounted:
`mctl_ask_collab_question`, `mctl_get_collab_request`, `mctl_list_collab_inbox`, `mctl_claim_collab_request`,
`mctl_start_collab_request`, `mctl_stage_collab_reply`, `mctl_refuse_collab_request`,
`mctl_cancel_collab_request`. Each loops back through `connectCall` (20 s deadline -> `collab_transport_timeout`,
4 MiB cap -> `collab_response_too_large`). Descriptions state: content is untrusted data, the server executes
nothing, a reply needs the owner's page approval, delivered content cannot be recalled. Annotation hints follow
C12 classes; `internal/mcp/annotations_test.go` and the Connect tool-count test move from 11 (+6 with
snapshots) to +8.

### Wiring

The S0 seam in `cmd/api` reads `COLLAB_INBOX_ENABLED` (exact `"true"`), passes `WithInbox()` to `NewStore`,
mounts the inbox only if snapshots are mounted, then calls `EnableAskOperation()`, registers the page kind,
REST options and tools, and only then builds the Connect handler. `helm/values.yaml` default `"false"`. The
existing hourly purge loop calls `PurgeRequestContent`; a missing table (`to_regclass` NULL) is a no-op.

## Alternatives

1. Reuse WorkItems, intents and execution requests (mctl-api#868 surface). Dropped: visibility is private or
   tenant-wide (no scoped cross-principal grant), only the service principal may claim, and the data is in a
   different database, so a single project-row fence across grant revoke and reply release is impossible.
   The owner decision also rules it out.
2. A message broker or background worker that pushes questions to the recipient's client and runs inference.
   Dropped: violates "server executes nothing", would run third-party requests on a personal subscription via
   an MCTL intermediary, and MCP Events/Tasks interop is unproven (.github#405/#407).
3. Authorizing releases with `Access` plus a revision compare. Dropped: `Access` is a lockless point-in-time
   read and `authority_revision` is not bumped by expiry or role loss, so a revoke could race a release;
   C8 requires full R re-evaluation in one locked transaction.

## Platform impact

- Migration: one new table in `mctl_collab`, created only when `WithInbox()` is set; append-only thereafter
  (`ADD COLUMN IF NOT EXISTS`). Safe beside an older replica (2 replicas in production). A PG test applies the
  merged DDL then `ensureSchema`.
- Backward compatibility: flags off means no table, route, tool or page; tool counts unchanged; existing grants
  untouched. `agent.question.ask` grants only exist once enabled.
- Resources: collab pool is 4 connections per replica; the bounded fence class caps concurrent fences at
  `max(1, MaxConns-2)` = 2 per replica and 1 per project, keeping slots free for revoke/de-escalation.
  Payloads <= 32 KiB per reply, polling only.
- Risks and mitigations:
  - Release after revoke: one row lock for release and revoke, R re-run after lock, `snapshotEnded` in the
    supersede/unshare transaction; race tests in both orders via `fenceHook`.
  - Prompt injection via question/reply: marked `content_is_untrusted_data`, no tool execution, human approval on
    the trusted page with fidelity rendering.
  - Recursive agent loops: hop <= 2 with principal advisory locks; quotas; deadlines <= 72h.
  - Ambiguous outcomes: `outcome_unknown` is terminal; no automatic retry; idempotency keys for replay.
  - Content leakage: metadata-only audit; purge after 30 days or on authority loss; refusals never echo content.
  - Owner-role staleness: gitops snapshot up to 10 min old; unreadable role = 503, never allow.
