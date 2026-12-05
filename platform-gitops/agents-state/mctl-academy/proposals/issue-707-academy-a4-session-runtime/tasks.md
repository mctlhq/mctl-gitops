# Tasks: issue-707-academy-a4-session-runtime

HOLD. This is a research proposal in `status: proposed`. No task below may start
without an owner GO bound to a fresh content digest, A2 (#705) done, and
decisions D1-D4 of `design.md`. No DevLoop, deploy, flag, scope, client or
account action is authorized by this file. Each PR is separate, default off, in
mctlhq/mctl-academy, against main at or after
`b52500b15219a04affd188068d96b7eefc46e7fb`.

## Gate 0

- [ ] 0.1 Independent review of requirements, design and tasks; P1/P2 resolved.
- [ ] 0.2 Owner records D1-D10; amend the proposal by PR.
- [ ] 0.3 Local spike, synthetic only: provider 1.7.29 superset consent, CIMD and
  operator client allowed scopes, old image booting with a newer migration. DoD:
  recorded results; a failed item returns the design to review.

## PR1: schema and domain (no surface)

- [ ] 1. Additive migration (two tables, index, erase trigger) with `down`.
- [ ] 2. `session/question-bank.mjs` with manifest check and `question_revision`.
- [ ] 3. `session/policy.mjs`, `store.mjs`, `service.mjs`: practice state machine,
  transaction and lock order, idempotency, serializer, retention purge.
- [ ] 4. `deleteUserAttempts` takes the learner lock and deletes sessions and
  attempts in one transaction.

## PR2: web adapter (flag `ACADEMY_SESSIONS`)

- [ ] 5. `/api/practice-sessions` routes, cookie session, same-origin writes,
  rate limit, 409 conflict body. No change to the practice screen.

## PR3: MCP read and step-up plumbing (`ACADEMY_MCP_SESSIONS=read`; needs D1, D3, D4)

- [ ] 6. `practiceScopes`, per-tool scope check, effective-scope intersection,
  403 challenge; baseline challenge and PRM unchanged.
- [ ] 7. `academy_get_session`, `academy_session_results`.
- [ ] 8. Consent labels and per-scope copy, PRIVACY.md rows and parity test,
  LEGAL.md note.

## PR4: MCP write (`ACADEMY_MCP_SESSIONS=write`; needs D2 and A2 evidence)

- [ ] 9. `academy_start_session`, `academy_submit_answer`,
  `academy_finish_session`, answer proof, client allowlist, app-only metadata.
- [ ] 10. Operator runbook: client scope update (D5), enable, disable, rollback.

## PR5: evidence

- [ ] 11. Load fixture and p95 report; threat-model test index; GO/NO-GO record.

## Tests (proposed; none run; synthetic users and local PostgreSQL 16 and 17)

- [ ] T1 State machine: every transition, terminal finished, `mock_exam` refused,
  expiry reported on read and persisted on write, one active session.
- [ ] T2 First answer: one attempt row; no UPDATE of attempts; skip writes none.
- [ ] T3 Replay: same key and payload returns identical feedback, zero writes,
  also after the session advanced or finished; changed payload conflicts.
- [ ] T4 Stale version and stale card: `version_conflict` with snapshot, no write.
- [ ] T5 Concurrency with held locks: two answers, double start, finish against
  submit, 50 parallel calls of one learner with pools 6+4 and no pool deadlock.
- [ ] T6 Atomicity: fault after the attempt insert leaves neither row nor version.
- [ ] T7 IDOR: B cannot get, answer, finish or read results of A; byte-identical
  `not_found`; no input field can name a user.
- [ ] T8 Leak scan: no key, flag, explanation or excerpt of an unanswered item in
  any payload, `_meta`, error, log or results page, web and MCP.
- [ ] T9 Quarantine: item removed or revised mid-session; two bundles served
  alternately; content restored; score denominator; results text withheld.
- [ ] T10 Eligibility: no non-published question is ever selected.
- [ ] T11 Scope: baseline token gets 403 on each tool with no write; read token
  cannot write; no scope appears without consent; flag off equals pinned SHA
  (tools, metadata, challenge, PRM, auth fingerprint).
- [ ] T12 Revocation: revoke before, during (held transaction) and after a write;
  disabled client; expired token; deleted user.
- [ ] T13 Erasure: clear history removes sessions, delayed retry creates no
  attempt, skip-only session removed; account deletion cascades, including
  against a concurrent submit.
- [ ] T14 Proof: missing, forged, other user, client, version or item, expired;
  non-allowlisted client; direct call by a non-Apps client writes nothing.
- [ ] T15 Parity: web progress and `academy_get_progress` equal after session
  answers; latest-attempt rule with a parallel `/api/attempts` write.
- [ ] T16 Migration: up, down, up; `attempts` rows unchanged; bounded lock wait;
  concurrent boot; old image on the new schema, including clear history.
- [ ] T17 Performance: p95 <= 200 ms submit on the stated fixture; record also
  start and get.
- [ ] T18 Regression proof: each of T3, T4, T8, T12, T13 fails when its control
  is reverted.

Existing content evidence checks, server, client and e2e suites stay required and
are not weakened.

## Rollback

Set `ACADEMY_MCP_SESSIONS=off`, then `ACADEMY_SESSIONS=off`, by reviewed gitops
change; roll the image back if needed. Keep the tables. Run `down` only on an
explicit owner decision. No attempt row is ever deleted by rollback.
