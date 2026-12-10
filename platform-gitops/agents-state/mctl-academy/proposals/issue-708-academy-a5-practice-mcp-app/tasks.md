# Tasks: issue-708-academy-a5-practice-mcp-app

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope,
client or account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A5-D1..D6 are
  recorded in `design.md`.)
- [ ] 0.3 Manifest dependencies done: A3 (#706, closed) and A4 (#707: PR1 and
  PR2 merged and the issue closed).

## A5a: view and local harness (one PR, test-only)

- [ ] 1. `session-widget` view under `tests/` for
  `ui://academy/session/1.0.0`, pinned SHA-256, size budget.
- [ ] 2. Test-only harness registering the session tools with the #746 schemas
  over the A4 service with synthetic fixtures; submit marked
  `visibility:["app"]`.
- [ ] 3. MCP submit latency run on the A4 T14 fixture; report as local and state
  which authorization steps it did not include.
- [ ] 4. Conformance note: commercial-host rows for this view `NOT_RUN`; the
  result is recorded as evidence under #708 and does not close it.

Tests (proposed, none run):
- T0 `answerable`: absent, false, string or stripped `_meta` gives no radios,
  Start, Skip or End; production results never carry it.
- T1 production unchanged: `tools/list`, `resources/list` and results of both
  endpoints byte-identical in both eras; production code registers no session
  tool, and a static check fails if it imports the harness.
- T2 no call without activation; select alone submits nothing; one in flight.
- T3 key recovery: two fixture banks differing only in the correct option give
  byte-identical pre-answer card DOM and messages.
- T4 retry after timeout reuses key and payload; exactly one attempt row.
- T5 every typed conflict: state replaced, nothing resent, notice shown.
- T6 remount with an old delivered result: controls disabled until Continue; no
  call on mount.
- T7 401/403, `not_found`, unreadable result: content cleared or marked unknown,
  never shown as recorded or as an empty finished session.
- T8 no `serverTools`: no answer control; no `openLinks`: no link.
- T9 keyboard-only run, focus, announcements, 320 px, host `AppBridge` in both
  eras; no network request or CSP violation from the iframe.
- T10 size and no external reference.

T0, T2, T3, T4 and T6 are shown to fail with their control reverted.

## Later and not authorized

- Server registration of the view behind `ACADEMY_MCP_PRACTICE_APP`: only after
  #746 delivers an MCP read mount, with a new task list and approval.
- External single-card acceptance (A5b): needs a permitted question set (D3) and
  trusted learner confirmation (D2), or an explicit owner decision accepting web
  handoff, which replaces neither D3 nor D2; consent copy and PRIVACY.md follow
  the #746 scope work. The host pilot is a further approval (A5-D5).

## Rollback

A5a ships nothing to production; revert the PR. No migration or data change.
