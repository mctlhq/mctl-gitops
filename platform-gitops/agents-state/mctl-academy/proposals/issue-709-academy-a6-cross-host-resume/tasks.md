# Tasks: issue-709-academy-a6-cross-host-resume

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file. Only #709 work is listed: web resume
and stale-state recovery, synthetic and local. The cross-adapter and host work
is #747.

## Gate 0

- [ ] 0.1 Independent review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A6-D1..D8 are
  recorded in `design.md`.)
- [ ] 0.3 Manifest dependency done: A4 (#707) with PR1-PR2 merged, including D12
  and D13.

## PR1: client recovery and web switch (flag `ACADEMY_WEB_PRACTICE_SESSIONS`, off)

- [ ] 1. Pure reducer for the recovery table, shared with the A5 view tests as a
  fixture table (the card stays a single hand-written file).
- [ ] 2. Session-backed `PracticeSession`, `recordServerAttempt`, 50-item
  "remaining" sessions with "start next", filter and domain mismatch notice,
  error and retry without local fallback, flag capability read.
- [ ] 3. Matrix file: L1 as PASS, FAIL or NOT_RUN.
- Tests (proposed, none run; synthetic users, local PostgreSQL 16 and 17):
  - T1 two clients, same item: one attempt row; loser adopts snapshot.
  - T2 old card after advance: nothing written, new question not answered.
  - T3 lost response then retry: same feedback, one row, one local log row, no
    POST to `/api/attempts`; reload instead of retry sends nothing and sync
    brings the row once. Same browser with the clock hours ahead and hours
    behind, with older synced rows from the old path: after answer, replay and
    resume the web progress equals the server's, one row per
    (questionId, attemptedAt), and unsynced rows still backfill.
  - T4 answer against finish, double finish, out-of-order retries.
  - T5 expiry, replace from another tab, blocked and changed content.
  - T6 clear history and account deletion from another device: `not_found`, no
    recreated row; sign-out and account switch show nothing of the other owner.
  - T7 unreadable store and network failure never render finished or zero.
    A6-D5: with the flag on, a failed session API (network failure, 5xx,
    unreadable body) shows an error with a retry control; no local queue is
    started and no practice answer is posted to `/api/attempts`.
  - T8 flag off equals base; guest never calls session routes.
  - T9 domain and course isolation; quota behaviour per A4 D12.
    A6-D2: the web starts a "remaining" session of 50 items (A4 `remaining`,
    never-attempted first); "start next" is a plain `remaining` start of 50: a
    question answered correctly in the finished session does not reappear;
    fewer than 50 remaining gives a smaller session; when nothing remains the
    start answers `no_eligible_questions` and the web shows that state, not an
    empty session.
    A6-D8: starting another filter or domain while a practice session is
    active shows a replace notice that says the active session ends and that
    parallel per-filter and per-domain queues are no longer kept; confirming
    replaces it, cancelling leaves the active session and its position
    unchanged.
  - T10 browser e2e: reload and second context resume the same position and
    option order, keyboard and phone width.
- T1, T2, T3 and T6, the no-fallback assertion of T7 and the D8 replace-notice
  assertion of T9 are shown to fail with their control reverted.

## Not authorized

Any MCP adapter or host leg (#746, #747), flag-on, scope or client change.

## Rollback

`ACADEMY_WEB_PRACTICE_SESSIONS` off. No attempt is deleted.
