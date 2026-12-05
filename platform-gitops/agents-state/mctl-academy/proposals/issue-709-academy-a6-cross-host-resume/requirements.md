# Academy A6: cross-host practice resume and stale UI recovery

## Context

Issue mctlhq/mctl-academy#709 (epic #634, roadmap v1.2 / A6) asks to prove
Web to ChatGPT/Claude to Web on the same stable user, session and exact
progress, with safe recovery from stale snapshots, concurrency, retries,
remount, expiry, revocation, deletion and retired questions, without a new
backend service. The manifest makes A6 depend on A5 (#708) and A4 (#707). The
owner GO of 2026-12-05 allows research, a proposal that stays `proposed`, and
independent review only.

It builds on `issue-707-academy-a4-session-runtime` ("A4") and
`issue-708-academy-a5-practice-mcp-app` ("A5"). A4 already defines the conflict
contract and assigns to A6 the cross-host proof and the move of the web practice
screen to sessions.

The full goal is **blocked**: a host cannot answer while A4 D2 is (c), cannot
show a question without D3, and A5 cannot complete while D2 stays so. The web
half and the recovery behaviour can be built and proven locally.

Evidence is pinned to mctl-academy main
`5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`.

## User stories

- AS a signed-in learner I WANT to continue a practice session on another tab,
  device or host exactly where the server says it is.
- AS a learner with a stale screen I WANT to be told that the session moved and
  to choose again, never to have my old choice applied elsewhere.
- AS a guest I WANT practice to work as today.

## Acceptance criteria (EARS)

Identity and progress
- THE SYSTEM SHALL resolve web and MCP callers to the same better-auth
  `user.id`; no email matching, linking step or caller-supplied user id.
- WHEN a session is read by any adapter THE SYSTEM SHALL return the same
  `sessionId`, `sessionVersion`, counts, current item and option order.
- WHEN a session answer is confirmed on the web THE SYSTEM SHALL add it to the
  device progress log with the server `attemptedAt`, as already synced, and
  SHALL NOT send it to `/api/attempts`; one accepted answer is exactly one
  `attempts` row and one log row per (questionId, attemptedAt).
- WHEN a session is resumed THE CLIENT SHALL sync progress, and a device clock
  ahead of or behind the server SHALL NOT make an older synced row hide the
  server's newer answer.

Stale and concurrent
- IF a mutation meets a typed conflict THEN THE CLIENT SHALL replace its state
  with the returned snapshot, discard the selection and idempotency key, state
  what happened and wait for a new action.
- IF the outcome of a mutation is unknown THEN THE CLIENT SHALL retry only with
  the same key and payload, or reload and send nothing.
- IF finish returns `session_finished` with a snapshot THEN THE CLIENT SHALL
  show that terminal state and its reason without another write.
- UNTIL an answer is committed THE SYSTEM SHALL send nothing derived from its
  key, in conflicts and replays too (A4).

Loss
- WHEN a grant is revoked, a login ends, history is cleared or the account is
  deleted THE next call SHALL be refused or `not_found`, and the client SHALL
  remove session content and SHALL NOT recreate or re-send anything.
- IF a read fails THEN THE CLIENT SHALL show an unknown state, never "no
  session", zero progress or finished.

Web switch
- WHILE the web session flag is off THE SYSTEM SHALL keep the web practice
  screen as at the base revision. Guest practice SHALL never create a session.
- THE SYSTEM SHALL add no service, worker, cron, poll or model call.

Proof
- THE SYSTEM SHALL record each cross-host leg as PASS, FAIL or NOT_RUN with
  client, version and surface. A synthetic client SHALL NOT count as a host.

## Out of scope

Enabling MCP writes or scopes; mock mode (A7); the practice card itself (A5);
offline answer queueing; new tools; any real account or host access without a
separate approval.
