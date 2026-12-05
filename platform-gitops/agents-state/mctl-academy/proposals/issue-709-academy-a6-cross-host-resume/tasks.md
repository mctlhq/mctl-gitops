# Tasks: issue-709-academy-a6-cross-host-resume

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review; P1/P2 resolved.
- [ ] 0.2 Owner records A6-D1..D7; manifest PR if A6-D1 (b).
- [ ] 0.3 A4 amended for A6-D3/D4 and PR1-2 merged.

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
    brings the row once.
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

## PR2: local cross-adapter proof (after A4 PR4)

- [ ] 3. L2: synthetic OAuth client reads the web session over `/mcp/me`;
  compare the exact-progress fields; another user's token gets `not_found`;
  revoke between two reads refuses.
- [ ] 4. L3 in the A5a harness only, if A5a exists.
- [ ] 5. Matrix file: L1-L5 with PASS, FAIL or NOT_RUN.

## Not authorized

L4 (separate approval, A6-D7), L5, any flag-on, scope or client change.

## Rollback

`ACADEMY_WEB_PRACTICE_SESSIONS` off. No attempt is deleted.
