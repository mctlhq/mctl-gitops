# Tasks: issue-709-academy-a6-cross-host-resume

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review; P1/P2 resolved.
- [ ] 0.2 Owner records A5-D6 and A6-D2..D8.
- [ ] 0.3 A5-D6 (b) manifest PR merged (else A4 and A5 done as issues); A4 PR1-2
  merged (with D12 and D13).

## PR1: client recovery and web switch (flag off)

- [ ] 1. Pure reducer for the recovery table, shared with the A5 view tests as a
  fixture table (the card stays a single hand-written file).
- [ ] 2. Session-backed `PracticeSession`, `recordServerAttempt`, filter and
  domain mismatch notice, flag capability read.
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
  - T8 flag off equals base; guest never calls session routes.
  - T9 domain and course isolation; quota behaviour per A6-D3.
  - T10 browser e2e: reload and second context resume the same position and
    option order, keyboard and phone width.
- T1, T2, T3 and T6 are shown to fail with their control reverted.

## PR2: local cross-adapter proof

- [ ] 3. L2a: test-only harness with synthetic questions serving the A4 read
  tools over the PR1 service; compare the exact-progress fields; another user
  gets `not_found`. It proves no OAuth behaviour.
- [ ] 4. L2b, only if A4 PR4 exists (D3): synthetic OAuth client on `/mcp/me`;
  revoke between two reads refuses.
- [ ] 5. L3 in the A5a harness only, after every A5a gate.
- [ ] 6. Matrix file: L1-L5 with PASS, FAIL or NOT_RUN.

## Not authorized

L4 (separate approval, A6-D7), L5, any flag-on, scope or client change.

## Rollback

`ACADEMY_WEB_PRACTICE_SESSIONS` off. No attempt is deleted.
