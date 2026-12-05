# Tasks: issue-707-academy-a4-session-runtime

HOLD. This is a research proposal in `status: proposed`. No task below may start
without an owner GO bound to a fresh content digest. No DevLoop, deploy, flag,
scope, client or account action is authorized by this file. Only #707 work is
listed: shared session domain, web adapter, scope and conflict-contract design
(the design is in `design.md`). MCP session tools, scope step-up, re-consent and
their validation (earlier PR3, PR4 and T15-T21) are #746. Each PR is separate,
default off, in mctlhq/mctl-academy, against main at or after
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Each PR merges only with the tests
listed under it. All tests are proposed, none run; synthetic users and local
PostgreSQL 16 and 17.

## Gate 0

- [ ] 0.1 Independent re-review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A2, #705, is closed;
  D1-D13 are recorded in `design.md`.)
- [ ] 0.3 Local spike before PR1: old image booting with a newer migration. A
  failed spike returns the design to review.

## PR1: schema, domain, erasure (release R1, all off)

- [ ] 1. Additive migration (four tables, indexes, trigger) with `down`.
- [ ] 2. `question-bank.mjs` with manifest check, public revision, keyed MAC.
- [ ] 3. `policy.mjs`, `store.mjs`, `service.mjs`: state machine, transaction and
  lock order, error mapping, idempotency, projections, per-channel caps (D7,
  D12), optional domain (D13), purge, stored score.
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
  - T9 erasure: clear removes sessions and receipts, delayed retry creates no
    attempt, account deletion cascades against a concurrent submit.
  - T10 migration up, down, up; attempts unchanged; bounded lock wait; old image
    on new schema, asserting both what the trigger erases and what survives
    (skip-only sessions).

## PR2: web adapter (flag `ACADEMY_SESSIONS`, release R2)

- [ ] 5. `/api/practice-sessions`: start (with replace), get, submit, finish,
  results; same-origin writes; rate limit; 409 conflict body.
- [ ] 6. PRIVACY.md (D9): practice sessions stored on the server, expiry after
  30 idle days, purge 90 days after finish or expiry, opportunistically at a
  start, with no guaranteed deletion deadline. Verify the published text before
  `ACADEMY_SESSIONS` is enabled anywhere; no enablement without it.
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

Each of T3, T7, T9 and T12 is shown to fail with its control reverted.
Existing content evidence, server, client and e2e suites stay required.

## Rollback

Turn `ACADEMY_SESSIONS` off and wait for all pods, then roll the image if needed.
Keep the tables; run `down` only on an owner decision. No attempt row is deleted
by rollback.
