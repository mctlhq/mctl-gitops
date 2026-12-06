# Tasks: issue-1232-feat-agent-connect-m3-durable-cross-user

Reference plan only: per the owner decision of 2026-12-03 each slice below is its own PR from a separate
worktree, gated by CI, Claude review on the current head and an independent security review with a mutation
table, and starts only after an explicit GO. Prerequisites: S0-A..S0-D merged (`withFence`, `accessInTx`,
store-owned allowed set, `SnapshotGate`, `snapshotEnded` no-op hook, wiring seam, Connect `/mcp` raw-byte
wrapper) and, for M3-2 and later, M2 snapshots (mctl-api#1231) merged. Slice labels are inferred; reconcile
them with the slice texts in the issue's first comment.

- [ ] 1. M3-1 Schema and core types — add `collab_requests` DDL in `internal/collab/schema_inbox.go` applied only
  with `WithInbox()`; add `Request`, `Reply`, `AskInput`, `ClaimInput`, `ReplyInput`, `RequestList`,
  `ReplyPreview`, `OperationAsk`, and the C14 M3 errors in `errors.go`; implement `effectiveState` and fill
  `snapshotEnded` to void pinned requests. — DoD: table absent without `WithInbox()`; append-only DDL test
  passes; `effectiveState` table test covers every C9 row.
- [ ] 2. M3-3 Ask, status, cancel (depends on 1) — `withAskFence` with sorted principal advisory locks; predicate
  R and `voidRequest`; hop and quota rules; ask idempotency; `RequestStatus` (sender sees reply only when
  completed and R passes; recipient sees metadata); `CancelRequest` (de-escalation). — DoD: TestPG ask/status
  /cancel/hop/quota tests green with `COLLAB_E2E_REQUIRE_DB=1`.
- [ ] 3. M3-4 Inbox, claim, start, refuse (depends on 1) — `Inbox` metadata page (50 + truncated) with
  `recipient_listed_at` set only after all reads; `Claim` with fence+1 and 15 m lease; repeatable `Start` with
  60 m lease; `RefuseRequest` with closed reason set. — DoD: stale fence, lapsed lease, claimed-by-other-key and
  closed-request tests green.
- [ ] 4. M3-5 Reply staging and approval store (depends on 1) — `StageReply` (outcome rules, 32 KiB, 20
  citations, screening, `VerifyCitations`, JCS reply digest); `GetReplyPreviewFor`, `ApproveReply`,
  `RejectReply` with digest compare; `PurgeRequestContent` hooked into the hourly purge loop. — DoD: digest
  golden test; replay/conflict tests; purge no-op when table missing.
- [ ] 5. M3-2 Real snapshot gate integration (depends on 2-4 and M2-2) — run the store against the M2
  `SnapshotGate` implementation instead of a test double; supersede/unshare void pinned requests. — DoD:
  end-to-end PG test across publish -> ask -> supersede -> `authority_lost`.
- [ ] 6. M3-6 REST, reply page, MCP tools, wiring (depends on 5) — `handlers_collab_inbox.go` eight routes with
  body caps and JCS precheck; `collabErrorCode` rows; `auditCollab` metadata rows; `collab_reply_page.go` page
  kind with C7 fidelity; `internal/mcp/collab_inbox.go` eight Connect tools; seam reads `COLLAB_INBOX_ENABLED`,
  calls `EnableAskOperation()`; `helm/values.yaml` default `"false"` and golden file; Connect tool count and
  annotation tests updated; `docs/collaboration.md` tool contract section. — DoD: boot test proves flags-off
  surface is unchanged and flags-on adds exactly 8 tools, 8 routes and 1 page kind.
- [ ] 7. M3-G Gate evidence (depends on 6) — compile per-PR mutation tables, `-race` race-test records,
  pass/skip counts, and the mapping from tests to #1232 acceptance bullets; label manual human replies as
  transport-only proof. — DoD: evidence attached to the issue; no release, activation or pilot implied.

## Tests

- [ ] T1. TestPGInboxTwoPrincipalsBothDirections: A asks on B's project, B claims/starts/stages, approves via page
  store call, A reads the reply; then reverse on A's project. Unrelated third gets request/project not found.
- [ ] T2. TestPGInboxCrossProjectDenied and TestPGInboxWithheldFactAbsent: citation to a source outside the pinned
  snapshot -> `ErrCitationInvalid`; a non-audience member cannot ask.
- [ ] T3. TestPGInboxForgedIdentity: sender/recipient/grant arguments are ignored; another principal's claim,
  reply, cancel are not-found.
- [ ] T4. TestPGInboxRevokeDuringWork: grant revoke, member remove, archive, unshare, supersede at each state ->
  `authority_lost`, content deleted, release fenced; both orders via `fenceHook`, run with `-race`.
- [ ] T5. TestPGInboxExpiredGrantAndRoleLoss: grant expiry and owner role loss void the request; role unavailable
  -> 503 and no state change.
- [ ] T6. TestPGInboxClaimRace and TestPGInboxStaleLease: two claims, claim vs refuse, lapsed lease then start ->
  `ErrStaleFence`; running lapse -> `outcome_unknown` with no retry.
- [ ] T7. TestPGInboxIdempotency: ask/claim/stage/approve replay and conflict; reject clears claim key.
- [ ] T8. TestPGInboxHopLimit: A->B, B->C, C->A concurrently and sequentially; third hop refused.
- [ ] T9. TestPGInboxQuotas: 3/20/30/3 limits -> `ErrLimitRequests`; revision-mismatched rows excluded.
- [ ] T10. TestInboxProhibitedContent: secretscan and collab profile on question and reply; refusal names rule only.
- [ ] T11. TestCollabInboxRESTBodyCaps and TestCollabInboxRawBytes: 256 KiB / 64 KiB caps, invalid UTF-8, lone
  surrogate, duplicate keys refused before decode.
- [ ] T12. TestCollabReplyPage: only recipient, fresh sign-in, fidelity marks, digest mismatch refused, authority
  loss hides question and reply.
- [ ] T13. TestConnectInboxToolsFlagMatrix: flags off -> no tools/routes/table and `agent.question.ask` refused in
  `RequestGrant`/`ConfirmGrant`/`Access`; on -> exactly 8 tools with `_collab_` names and no approve verbs.
- [ ] T14. TestCollabInboxAuditRedaction: audit, events and logs carry no question, reply or path.
- [ ] T15. TestPGPurgeRequestContent: 30-day purge, purge on definitive R failure, missing table no-op.

## Rollback

Set `COLLAB_INBOX_ENABLED` to `"false"` (or leave it at the chart default) in
`platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml` and bump `ROLLOUT_MARKER`: tools, routes and
the reply page vanish, `agent.question.ask` is refused, content becomes unreachable, and the hourly purge keeps
deleting request content. The table stays (append-only schema); no down-migration. If `COLLAB_ENABLED` itself is
turned off or an image without the feature is deployed, purge stops: the runbook requires restoring a purging
configuration before the 30-day retention ends, or an owner-approved manual NULLing of the content columns of
`collab_requests`.
