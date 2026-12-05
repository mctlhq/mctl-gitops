# Tasks: issue-710-academy-a7-mock-exam-policy

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
content action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review; P1/P2 resolved.
- [ ] 0.2 Owner records A7-D1..D7; manifest PR if A7-D1 as recommended.
- [ ] 0.3 A4 PR1-2 merged, including refusal of mock rows on every route.

## PR1: policy and domain (flag off)

- [ ] 1. Additive migration with `down`; availability function; selection.
- [ ] 2. Mock policy: actions, receipts, expiry, finalization, projections,
  purge exclusion.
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
    payload conflicts.
  - T6 expiry race with held locks: answer, finish, get and start around
    `expires_at`; late answer never applied; one finalization, one attempt per
    recorded item; fault mid-finalization leaves nothing.
  - T7 finalization instant: later practice answer stays latest.
  - T8 unanswered per A7-D2; zero-answer abandonment; withdrawn pending and
    answered items; denominator and domains stored once.
  - T9 erasure and account deletion against finalization; purge keeps
    unfinalized mocks.
  - T10 migration up, down, up; old image refuses mock rows.
  - T11 finalization and submit latency, reported against the A4 fixture.

## PR2: web adapter and web mock (flag `ACADEMY_MOCK_SESSIONS`)

- [ ] 3. Routes, availability endpoint, server-backed mock screens for signed-in
  learners, disclosure copy for bank size and non-proctored use.
- Tests: T12 IDOR, CSRF; T13 progress parity with the old client mock for equal
  answers; T14 no double attempt through `recordAttempt` or backfill; T15 e2e
  reload, second device, expiry with the tab closed; T16 guest unchanged, flag
  off equals base.

## PR3: MCP read shape (needs A4 PR4, D3; flag off)

- [ ] 4. `position`, mock projections, `mockAvailability` (A7-D6).
- Tests: T4 and IDOR over MCP; MCP read of an expired mock writes nothing and
  discloses no score; no mutation tool listed; flag off byte-identical.

T4, T6, T8 and T14 are shown to fail with their control reverted.

## Not authorized

MCP mock mutations (A4 D2), content replenishment, activation.

## Rollback

Turn `ACADEMY_MOCK_SESSIONS` off; wait for all pods; keep tables. Never roll
below a release that refuses mock rows while mock rows exist.
