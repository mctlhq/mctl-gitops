# Tasks: issue-710-academy-a7-mock-exam-policy

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
content action is authorized by this file. Only #710 work is listed: mock policy
in the domain and web, and the public availability counts.

## Gate 0

- [ ] 0.1 Independent review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A7-D2..D8 are
  recorded in `design.md`.)
- [ ] 0.3 Manifest dependency done: A6 (#709); A4 PR1-2 merged, including
  mock-row refusal and the purge skip.

## PR1: policy and domain (flag off)

- [ ] 1. Additive migration with `down`; availability function; selection.
- [ ] 2. Mock policy: actions, receipts, expiry, finalization (unanswered per
  A7-D2), projections including `items[].selectedOptionId` (A8-D3), 90-day
  deletion of unfinished mocks, PRIVACY.md.
- Tests (proposed, none run; local PostgreSQL 16 and 17):
  - T1 all seven courses on a fixture shaped like the table: five start with
    exact per-domain quotas and unique ids, two return `mock_unavailable` with
    the stated deficits while practice starts; quota sum mismatch fails closed;
    unreadable bank is an error.
  - T2 boundary domains (exactly the quota, one short); a bundle change between
    availability and start.
  - T3 over many seeded runs: membership, no repeat inside a mock, uniform
    sampling, grouped order.
  - T4 key recovery: two banks differing only in correct options give
    byte-identical snapshots, replays, conflicts, active results, progress and
    logs through any sequence of answer, revise, clear and flag. Must fail if
    `counts.correct` is returned.
  - T5 revision and receipts: old key replays its record with no write; changed
    payload conflicts; a replay on an expired mock finalizes first and returns
    the final snapshot. Start refuses `filter`, `size`, `domainId` and stores
    `filter='all'`.
  - T6 expiry race with held locks: answer, finish, get and start around
    `expires_at`; late answer never applied; one finalization, one attempt per
    recorded item; fault mid-finalization leaves nothing.
  - T7 finalization instant: later practice answer stays latest.
  - T8 unanswered per A7-D2; zero-answer abandonment; withdrawn pending and
    answered items; denominator and domains stored once.
  - T9 erasure and account deletion against finalization; purge keeps
    unfinished mocks up to 90 days after `expires_at` and deletes older ones
    with no attempt written; a locked one is skipped.
  - T10 migration up, down, up; old image refuses mock rows.
  - T11 finalization and submit latency, reported against the A4 fixture.

## PR2: web adapter and web mock (flag `ACADEMY_MOCK_SESSIONS`)

- [ ] 3. Routes, availability endpoint, server-backed mock screens for signed-in
  learners, disclosure copy for bank size and non-proctored use.
- [ ] 4. `mockAvailability` on `academy_course` behind
  `ACADEMY_MCP_MOCK_AVAILABILITY` (A7-D6); no D3 or #746 dependency. Test: flag
  off byte-identical; flag on adds counts only and the shipped catalogue view
  still reads the course.
- Tests: T12 IDOR, CSRF; T13 progress parity with the old client mock for equal
  answers; T14 no double attempt through `recordAttempt` or backfill; T15 e2e
  reload, second device, expiry with the tab closed; T16 guest unchanged, flag
  off equals base.

T4, T6, T8 and T14 are shown to fail with their control reverted.

## Not authorized

The MCP mock read shape (A8, needs #746), MCP mock mutations (A4 D2), content
replenishment, activation.

## Rollback

Turn `ACADEMY_MCP_MOCK_AVAILABILITY` and `ACADEMY_MOCK_SESSIONS` off; wait for
all pods; keep tables. Never roll below the A4 PR1 release while mock rows exist.
