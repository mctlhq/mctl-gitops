# Academy A6: web practice resume and stale-state recovery

## Context

Issue mctlhq/mctl-academy#709 (epic #634, A6) was opened as cross-host practice
resume and stale UI recovery. The epic manifest as changed by mctlhq/.github#459
(owner approved 2026-12-05; recorded on #709) narrowed it: **#709, and this
proposal, cover web resume and stale-state recovery, synthetic and local** -
stale `sessionVersion` snapshot without mutation or answer leak, resync notice,
no replay onto another question, idempotent concurrent answer and finish,
retries, remount, expiry, revoke and delete, retired questions. The
Web -> ChatGPT or Claude -> Web proof is work item `a6-hosts`, issue
mctlhq/mctl-academy#747 (binding: mctlhq/.github#460, open when this was
amended), and closing #709 does not satisfy it. That design is kept, labelled,
in `design.md`, "Tracked by #747".

The manifest makes `a6` depend on `a4` (#707) only; it no longer waits for A5.
`a6-hosts` depends on `a6`, `a4-mcp` (#746) and `a5` (#708).

It builds on `issue-707-academy-a4-session-runtime` ("A4"), which defines the
conflict contract and assigns the web practice switch to A6. A4 D2 (decided): no
scored writes over MCP; the path forward, when wanted, is that the learner
submits the choice on a signed-in, same-origin Academy page. A4 D3 (decided): no
Academy question-bank payload (questions, options, explanations, excerpts) to AI
hosts without written permission; a separately approved pilot may use a small,
explicitly licensed set passing the same eligibility and evidence checks, with
fresh consent for any further learner data. Neither blocks the web scope of this
issue. The proposal stays `proposed`.

Evidence is pinned to mctl-academy main
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`; the cited web practice and progress
files are unchanged since the earlier pin `5e4d7af`.

## User stories

- AS a signed-in learner I WANT to continue a practice session in another tab or
  on another device exactly where the server says it is.
- AS a learner with a stale screen I WANT to be told that the session moved and
  to choose again, never to have my old choice applied elsewhere.
- AS a guest I WANT practice to work as today.

## Acceptance criteria (EARS)

Identity and progress
- THE SYSTEM SHALL identify the learner only by the web session's better-auth
  `user.id`; no caller-supplied user id.
- WHEN a session is read again after a reload, in another tab or on another
  device THE SYSTEM SHALL return the same `sessionId`, `sessionVersion`, counts,
  current item and option order.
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
- WHEN a login ends or is revoked, history is cleared or the account is deleted
  THE next call SHALL be refused or `not_found`, and the client SHALL remove
  session content and SHALL NOT recreate or re-send anything.
- IF a read fails THEN THE CLIENT SHALL show an unknown state, never "no
  session", zero progress or finished.

Web switch
- WHILE the web session flag is off THE SYSTEM SHALL keep the web practice
  screen as at the base revision. Guest practice SHALL never create a session.
- WHILE the web session flag is on THE CLIENT SHALL start "remaining" sessions
  of 50 items with "start next" (A6-D2), and IF the session API fails THEN it
  SHALL show an error with retry and SHALL NOT fall back to the local queue
  silently (A6-D5).
- WHEN the page's filter or domain differs from the active session's THE CLIENT
  SHALL say that switching ends the other queue and offer replace (A6-D8).
- THE SYSTEM SHALL add no service, worker, cron, poll or model call.

Proof
- THE SYSTEM SHALL record the web to web leg as PASS, FAIL or NOT_RUN with
  browser and surface. A local or synthetic result SHALL NOT be reported as a
  host result.

## Tracked by #747, not part of this proposal's implementation

Criteria kept from the earlier revision. They belong to work item `a6-hosts`
(#747), or to the MCP surface of #746 it depends on, and closing #709 does not
satisfy them.

- THE SYSTEM SHALL resolve web and MCP callers to the same better-auth
  `user.id`; no email matching or linking step.
- WHEN a session is read by any adapter THE SYSTEM SHALL return the same
  `sessionId`, `sessionVersion`, counts, current item and option order.
- WHEN a grant is revoked THE next MCP call SHALL be refused.
- THE SYSTEM SHALL record each cross-host leg as PASS, FAIL or NOT_RUN with
  client, version and surface. A synthetic client SHALL NOT count as a host.

## Out of scope

MCP session tools, scopes and their validation (#746); the host round trip
(#747); mock mode (A7); the practice card itself (A5); offline answer queueing;
new tools; any real account or host access.
