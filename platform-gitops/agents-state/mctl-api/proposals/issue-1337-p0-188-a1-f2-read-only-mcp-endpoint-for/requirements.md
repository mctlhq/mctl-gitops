# A1/F2: read-only MCP endpoint for Codex orchestrator status, task status and released results

## Context

mctlhq/mctl-claude-remote#188 asks whether the owner can follow the existing Codex
orchestrator from text ChatGPT (Voice later). The canonical report
(`docs/voice-orchestrator-spike-188.md` in mctl-claude-remote, sections 5, 6, 10.1 and 12)
recommends option A, an outbound projection, for the read path A1. A publisher on the bridge
host builds a small allowlisted projection of orchestrator health, task states and
explicitly released results, and pushes it out. An MCTL MCP endpoint serves that projection
to ChatGPT. Neither ChatGPT nor mctl-api ever gets a route to the Codex control socket, raw
logs or privileged APIs. The report splits A1 into F1 (bridge side: owner and release marker
on tasks, read-only Valkey user, publisher) and F2 (mctl-api side: own OAuth audience,
principal list, three read-only tools, audit). This proposal is F2.

The owner gave GO on 2026-12-14 to *prepare* A1 next to #150 (orchestrator isolation), not to
release it. This proposal covers code and tests only, with the feature off by default. It
includes no deploy, no DNS or ingress change, no ChatGPT connector registration, no
credentials and no host tests. Each of those needs a separate GO, and the implementation
itself needs a separate digest-bound approval. The F1 projection contract is a dependency.
Contract and mock tests can proceed against a fixture of that contract before F1 lands.

## User stories

- AS the owner, using text ChatGPT, I WANT to read the orchestrator's health, the state of
  one of my tasks and a result the orchestrator released to me SO THAT I can follow
  progress away from the Mac mini, without giving ChatGPT any authority over Codex.
- AS the platform operator I WANT access to rest on a dedicated audience, an explicit
  principal list and a live grant SO THAT the shared `mctl` scope or a token for another
  resource can never read this data, and a revocation takes effect on the next call.
- AS the platform operator I WANT the bridge-host publisher to write only through an
  ordered, fenced, schema-checked ingest SO THAT a replaced, replayed or malformed push can
  never change what ChatGPT sees.
- AS a security reviewer I WANT every read and push audited without result text, tokens or
  raw report data, and every guard paired with a mutation test SO THAT the boundary can be
  reviewed independently.

## Acceptance criteria (EARS)

Feature gate and isolation
- WHILE `ORCH_STATUS_ENABLED` is not exactly `true`, or any readiness input is missing
  (principal mode, projection store, principal list, client binding, CIMD advertised), THE
  SYSTEM SHALL answer every request to the orchestrator-status resource host with 503
  `orch_status_unavailable`, refuse an authorization request for the orchestrator-status
  resource with `invalid_target`, and answer the ingest routes with 503.
- THE SYSTEM SHALL serve the orchestrator-status MCP endpoint from an isolated registry
  that registers exactly three tools: `get_orchestrator_status`, `get_task_status` and
  `get_task_result`. It SHALL register no tool of the main or Connect registries.
- THE SYSTEM SHALL annotate all three tools read-only, non-destructive, idempotent and
  closed-world. No tool SHALL take an argument other than `task_id` (and
  `get_orchestrator_status` takes none).
- THE SYSTEM SHALL contain no code path from the orchestrator-status package to a general
  shell, a direct socket or Codex app-server, a turn start, an approval or grant decision,
  an Argo or Temporal submission, or any external write.

Authentication, audience and grant (A1-5, A1-6, scope)
- WHEN a token is presented to the orchestrator-status endpoint THE SYSTEM SHALL require a
  valid signature, the configured issuer, an unexpired token, an audience exactly equal to
  the orchestrator-status resource, a principal on `ORCH_STATUS_PRINCIPALS`, the configured
  client id, and a live grant named by the token's grant claim. Otherwise it SHALL answer
  `unauthorized`.
- IF a token's audience contains the orchestrator-status resource together with any other
  value THEN THE SYSTEM SHALL refuse it at verification (`aud_mismatch`).
- IF a token whose audience is the orchestrator-status resource is presented to any
  main-router or Connect route (main `/mcp` included) THEN THE SYSTEM SHALL answer 401
  `invalid_token`.
- IF a token for any other audience (default API, Connect, Glovo, support, a downstream
  resource) is presented to the orchestrator-status endpoint THEN THE SYSTEM SHALL answer
  401 and run no tool.
- WHEN a grant is revoked, or its principal is removed from `ORCH_STATUS_PRINCIPALS`, THE
  SYSTEM SHALL refuse the next tool call of any token minted under that grant, even before
  the token's expiry.
- IF the grant cannot be read THEN THE SYSTEM SHALL answer `unavailable`, never `ok`.
- THE SYSTEM SHALL mint orchestrator-status access tokens with a lifetime of at most one
  hour.

Typed outcomes and foreign IDs (A1-4)
- THE SYSTEM SHALL answer every tool call with exactly one outcome from the closed set
  `ok`, `not_found`, `not_released`, `stale`, `unavailable`, `unauthorized` and
  `rate_limited`. Every answer except `unauthorized` SHALL carry `observed_at` and `age_s`
  of the projection it was read from, when one exists.
- WHEN the projection is fresh (age within the freshness limit), was built from a complete
  source read, and has not been invalidated by a reported failure, THE SYSTEM SHALL answer
  `not_found` for a `task_id` that has no record owned by the caller. The answer SHALL carry
  the time of that read. This applies equally to unknown ids, foreign ids and malformed
  ids.
- WHILE the projection is stale, partial or invalidated, THE SYSTEM SHALL answer every
  `task_id` that has no record owned by the caller with the same `stale` or `unavailable`,
  never `not_found`.
- IF the projection store read fails or returns an unexpected shape THEN THE SYSTEM SHALL
  answer `unavailable`, never an empty or `not_found` answer.
- THE SYSTEM SHALL never return a list of task ids.

Released results (A1-14)
- WHEN `get_task_result` names a task owned by the caller whose result the orchestrator
  marked for release THE SYSTEM SHALL return the stored bytes (at most 16 KiB), their
  sha256 digest, `released_at`, `truncated`, `advisory: true` and an `untrusted_data`
  marker.
- WHEN the projection is fresh and complete and its release marker for that task was read
  and says "not released" THE SYSTEM SHALL answer `not_released` with no text.
- IF the release marker could not be read, or the projection is stale, partial or
  invalidated, THEN THE SYSTEM SHALL answer `unavailable` or `stale`, never `not_released`.
- THE SYSTEM SHALL never record a released result as a review receipt, and SHALL never let
  it satisfy any review gate.

Ingest ordering and validation (A1-12, A1-13, A1-15)
- THE SYSTEM SHALL accept a projection push only from the configured publisher principal,
  and SHALL confine that principal to the ingest routes.
- WHEN a push arrives THE SYSTEM SHALL, in one database transaction, accept it only if its
  epoch equals the active publisher epoch and its sequence is greater than the last
  accepted sequence. Otherwise it SHALL refuse the push, count it by reason and leave the
  projection unchanged.
- WHILE a new publisher epoch has been activated but the new publisher has not pushed yet,
  and after the projection was deleted by retention, THE SYSTEM SHALL keep refusing pushes
  from older epochs and replays of accepted sequences. The epoch and last sequence SHALL be
  stored apart from the projection and outlive it.
- IF a push carries a field outside the allowlist, a wrong type, an over-long value, a task
  without an owner principal, or a result over 16 KiB THEN THE SYSTEM SHALL refuse the
  whole push, count it, and leave the projection unchanged.
- WHEN the publisher reports a failed source read, or a push does not prove a complete
  consistent source read, THE SYSTEM SHALL mark the projection as not supporting
  `not_found` or `not_released` until a later complete push is accepted.

Bounds, audit and retention
- THE SYSTEM SHALL rate limit tool calls per principal and answer `rate_limited` beyond the
  limit.
- WHEN a tool call or a push completes or is refused THE SYSTEM SHALL write an audit row
  with the principal, client id, tool or push kind, task id, outcome and time. The row SHALL
  contain no result text, no token and no raw push body.
- THE SYSTEM SHALL delete projection rows and released results older than the retention
  period (default 7 days), and SHALL keep publisher epoch state.

## Out of scope

- F1 on the bridge host (mctl-claude-remote): the owner field on task records, the release
  marker, the read-only Valkey user, the publisher, and its complete-read proof.
- Any deploy, ingress or DNS change, publisher credential issuance, ChatGPT connector
  registration, Vault secret, or host test. Each needs a separate GO.
- Voice ChatGPT (V-1). Text ChatGPT comes first.
- The write path B / F6 (submit task, say, interrupt, Codex review dispatch). It remains
  HOLD. No write tool is added.
- `orch_log` or any raw thread text.
- #150 orchestrator isolation (F3, F4).
- Authenticated review receipts: a released result is advisory only.

## Open questions

- Resource identity: this proposal uses a dedicated code-constant host modeled on Connect
  (placeholder `orch.mctl.ai`, resource `https://orch.mctl.ai/mcp`). The final name, or a
  path on the existing API host instead, is an owner choice before release. Nothing is
  registered by this proposal.
- ChatGPT's CIMD client: the exact `client_id` URL and token endpoint auth method
  (expected public client with PKCE, not `private_key_jwt` as the existing `bridge_read`
  policy requires) must be confirmed at the release gate. The code takes them from config.
- Complete-read proof: this proposal requires the push to carry a source snapshot proof
  (assumed: a source version counter read before and after, equal, plus a source read id).
  F1 must confirm which proof the Valkey bridge can actually give. Without one, mctl-api
  never answers `not_found` or `not_released`.
- Freshness limit: proposed default 90 s, assuming F1 pushes on change and at least every
  30 s (three missed timers). F1 must confirm the timer.
- Publisher identity issuer: as with the bridge provider (`internal/auth/bridge_provider.go`),
  no production issuer is assumed. Static tokens exist for tests only until the release GO
  picks one.
- Thread binding: one configured thread and one owner principal per the report. Whether
  `ORCH_STATUS_PRINCIPALS` ever needs more than the owner is left open. The code accepts a
  list, deployed with one entry.
