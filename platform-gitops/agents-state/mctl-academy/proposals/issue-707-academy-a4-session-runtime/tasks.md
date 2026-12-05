# Tasks: issue-707-academy-a4-session-runtime

HOLD. This is a research proposal in `status: proposed`. No task below may start
without an owner GO bound to a fresh content digest and A2 (#705) done. The A4
execution slices are PR1 and PR2. PR3 and
PR4 are not A4: they are tracked under `a4-mcp` below, pending an issue binding
and a separate authorization. Owner `mashkovd` recorded on #707 on 2026-12-05
([comment](https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193)):
"A4: D1, D4-D13 as recommended." With D2 and D3, already recorded, this settles
D1-D13 (`design.md`) and authorizes no task here. No DevLoop, deploy, flag, scope, client or account
action is authorized by this file. Each PR is separate, default off, in
mctlhq/mctl-academy, against main at or after
`5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`. Each PR merges only with the tests
listed under it. All tests are proposed, none run; synthetic users and local
PostgreSQL 16 and 17.

## Gate 0 (A4)

- [ ] 0.1 Independent re-review of this proposal; P1/P2 resolved.
- [ ] 0.2 Verify that `requirements.md`, `design.md` and this file match the
  recorded choices (D1-D13, with the #707 comment above for D1 and D4-D13); any
  mismatch or changed choice is amended by PR before 0.3.
- [ ] 0.3 After 0.1 and 0.2, a fresh owner approval bound to the content digest
  of the reviewed proposal. The proposal review and this approval are separate
  from the review of any later implementation PR, which replaces neither.
- [ ] 0.4 Local spike before PR1: old image booting with a newer migration. A
  failure returns the design to review.

## PR1: schema, domain, erasure (release R1, all off)

- [ ] 1. Additive migration (four tables, indexes, trigger) with `down`.
- [ ] 2. `question-bank.mjs` with manifest check, public revision, keyed MAC.
- [ ] 3. `policy.mjs`, `store.mjs`, `service.mjs`: state machine, transaction and
  lock order, error mapping, idempotency, projections, caps, purge, stored score.
- [ ] 4. `deleteUserAttempts`: learner lock, sessions and attempts, one
  transaction.
- Tests (service level):
  - T1 state machine: transitions, terminal finished, `mock_exam` refused,
    expiry derived then persisted, blocked all-withdrawn state and both exits,
    replace needs id and version. With a seeded mock row: get by id and course,
    submit, finish and results answer `mode_not_available` with no content and
    no write, and the purge keeps it while unfinished.
  - T2 first answer writes one attempt; skip none; no UPDATE of attempts.
  - T3 replay: submit and start (new and resumed) return the recorded result
    with zero writes, also after advance or finish; changed payload conflicts.
    Resumed receipts never exceed 20 per session; the creating one survives.
    Feedback `attemptedAt` equals the string `GET /api/attempts` returns.
  - T4 stale version or card: conflict with snapshot, no write.
  - T5 held locks: two answers, double start, finish against submit, 50 parallel
    calls with pools 6+4; `55P03`, `57014` give `temporarily_unavailable`.
  - T6 fault after attempt insert leaves no row and no version change.
  - T7 content change: answered, pending and skipped items, revised, key-only
    changed and removed, in active, finished and expired sessions; stored score
    unchanged; two bundles alternating; content restored.
  - T8 eligibility: no non-published question selected, domain filter honoured;
    caps per channel and purge, including another learner's expired session.
  - T9 erasure: clear on the new release removes sessions and receipts, also
    those with only skipped or unanswered items; delayed retry creates no
    attempt; account deletion cascades against a concurrent submit.
  - T10 migration up, down, up; attempts unchanged; bounded lock wait; old image
    on new schema, for rollback, asserting both what the trigger erases (sessions
    with an answer) and the known limit of what survives an old-image clear
    (sessions with only skipped or unanswered items).

## PR2: web adapter (flag `ACADEMY_SESSIONS`, release R2)

- [ ] 5. `/api/practice-sessions`: start (with replace), get, submit, finish,
  results; same-origin writes; rate limit; 409 conflict body.
- [ ] 6. Client recording boundary (`design.md`): a session-backed answer never
  goes through the legacy recording call or sits unsynced in the local progress
  log; any local row comes from server feedback, already synced. Guest and old
  SPA flow unchanged. No practice screen switch (A6, D6).
- [ ] 7. PRIVACY.md states session retention as in D9, including no guaranteed
  deletion deadline, before `ACADEMY_SESSIONS` is turned on.
- Acceptance: one session-backed answer yields exactly one `attempts` row and no
  legacy `POST /api/attempts` from the local progress log or reconnect backfill.
- Tests:
  - T11 IDOR: byte-identical `not_found`; no input names a user; CSRF.
  - T12 key recovery: build two bundles differing only in which option is
    correct, with fixed ids and shuffle; every pre-answer body, header, error and
    log line of every route is byte-identical (session ids and times pinned).
    Must fail if `correct` is added to the public revision or `bank_version` is
    sent.
  - T13 parity: progress equal after session answers; latest-attempt rule with a
    parallel `/api/attempts` write.
  - T14 p95 submit on the stated fixture; record start and get; report statement
    count.
  - T22 one write per session answer, with the real client progress log against
    the server: accepted answer; lost response then retry with the same key;
    timeout, then offline and reconnect backfill; reload and server sync. No
    legacy `POST /api/attempts` for that answer, exactly one `attempts` row once
    accepted and none otherwise, at most one local row per (questionId,
    `attemptedAt`), never unsynced. Control: guest and old SPA answers still post
    and backfill as at the pinned SHA.

T3, T7, T9, T12 and T22 are each shown to fail with their control reverted.
Existing content evidence, server, client and e2e suites stay required.

## Rollback (A4)

Turn `ACADEMY_SESSIONS` off and wait for all pods, then roll the image if needed.
An old image's clear leaves sessions with only skipped or unanswered items (T10).
Keep the tables; run `down` only on an owner decision. No attempt row is deleted
by rollback.

## `a4-mcp`: required later milestone, not part of A4

Pending an issue binding and a separate authorization; no issue is bound. Nothing
here gates A4 or may start under an A4 approval. The labels PR3 and PR4 are kept
because other wave proposals refer to them.

Entry, in addition to the binding and authorization:

- [ ] M.1 Verify, before PR3, that this milestone's design and tasks match the
  recorded D1, D4, D5 and D11. D2 and D3 constrain this milestone. None of these
  decisions is the binding or the authorization.
- [ ] M.2 Local spikes before PR3, on provider and cimd 1.7.29; a failed item
  returns the design to review: consent replace and narrowing; authorize
  before-hook reading the session and consent, filling and refusing scopes; CIMD
  row contents before and after refetch; old image on CIMD rows and refresh.

### PR3: scope floor (latch `ACADEMY_PRACTICE_SCOPES`, release F; per D1, D4, D5, D11)

- [ ] M.3 Provider options, authorize hook, consent labels, per-scope copy,
  PRIVACY.md and parity test; operator commands to update one client's scopes
  with `specDigest` and to revoke practice grants; rollback runbook.
- Tests:
  - T15 AS metadata, PRM and 401 challenge unchanged (existing T15a passes);
    authorize without scope yields baseline; latch off equals the pinned SHA.
  - T16 step-up, both orders: baseline then step-up keeps an existing token and a
    second token of the client; step-up then baseline re-login without
    `prompt=consent` keeps practice consent; with `prompt=consent` or unticked
    scope the pair is revoked (asserted, documented); union challenge then
    widens without revoking.
  - T17 CIMD: row scopes after register and refetch; with the tools flag off a
    new practice scope is refused, an authorize covered by an existing practice
    consent still succeeds without narrowing, and the signed-out path is checked
    after login; simulated downgrade without revoke fails refresh, with the
    revoke step the learner can reconnect for progress; operator row update, and
    a stale create reports `conflict`.

### PR4: MCP read (flag `ACADEMY_MCP_SESSION_READ`; within D3)

Sends no Academy question-bank payload to a host without written authorization.
A separately approved pilot may use a small explicitly licensed set with the
existing eligibility and evidence checks.

- [ ] M.4 `academy_get_session`, `academy_session_results`, per-tool scope check,
  effective scopes, union 403 challenge; LEGAL.md and licence text per D3.
- Tests:
  - T18 baseline token gets 403 on both tools; no write tool is listed or
    callable; flag off leaves the tool list unchanged.
  - T19 key recovery (T12) and IDOR over MCP, text, `structuredContent`, `_meta`.
  - T20 revoke before a call, disabled client, expired token, deleted user.
  - T21 p95 of both tools with bearer check.

T16 is shown to fail with its control reverted. Existing content evidence,
server, client and e2e suites stay required.

### Deferred: MCP start, submit and finish

Excluded while D2 stands: no scored writes over MCP, and the learner submits on
Academy's signed-in same-origin web page. Preconditions: owner changes D2, A5
evidence from a local or synthetic App, a proposal amendment (web confirmation
under D2 b, or an explicit waiver of the #634 gate under D2 a), `practice.write`
created by the owner. Its tests include missing, forged or foreign view receipt
or confirmation, direct non-Apps call, consent lock against a held revocation.

### Rollback (`a4-mcp`)

Turn `ACADEMY_MCP_SESSION_READ` off first, then follow the A4 rollback if needed.
Keep `ACADEMY_PRACTICE_SCOPES` on and stay at or above release F; to go below,
first run the practice-grant revoke with its own GO.
