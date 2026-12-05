# Tasks: issue-708-academy-a5-practice-mcp-app

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope,
client or account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review; P1/P2 resolved.
- [ ] 0.2 Owner records A5-D1..D6 (and the A4 decisions they depend on).
- [ ] 0.3 A5-D6 (b) manifest PR merged (otherwise wait for A3 and A4 as whole
  issues); A3 (#706) and A4 (#707) PR1 merged. Server registration of the view
  (task 1 flag) also needs A4 PR4.

## A5a: view and local harness (one PR, flag off)

- [ ] 1. `session-widget.mjs` and `.html`, `ui://academy/session/1.0.0`, pinned
  SHA-256, size budget; flag `ACADEMY_MCP_PRACTICE_APP`.
- [ ] 2. Test-only harness registering the A4 deferred tools over the A4 service
  with synthetic fixtures; submit marked `visibility:["app"]`.
- [ ] 3. MCP submit latency run on the A4 T14 fixture; report as local.
- [ ] 4. Conformance note: host matrix rows `NOT_RUN`.

Tests (proposed, none run):
- T0 `answerable`: absent, false, string or stripped `_meta` gives no radios,
  Start, Skip or End; production results never carry it in any flag combination.
- T1 flag off: `tools/list`, `resources/list`, results byte-identical in both
  eras; production code registers no write tool in any flag combination, and a
  static check fails if it imports the harness.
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

## A5b: not authorized

Preconditions: A4 D2 changed, D3 granted, `practice.write` created by the owner,
A4 amended with its deferred write tests, consent copy and PRIVACY.md. Host
pilot is a further approval (A5-D5).

## Rollback

Turn `ACADEMY_MCP_PRACTICE_APP` off. No migration or data change.
