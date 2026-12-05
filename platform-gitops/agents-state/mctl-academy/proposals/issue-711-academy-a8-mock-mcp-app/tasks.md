# Tasks: issue-711-academy-a8-mock-mcp-app

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review; P1/P2 resolved.
- [ ] 0.2 Owner records A8-D1..D6; A7 amended if A8-D3 accepted.
- [ ] 0.3 A7 (#710) PR1-2 merged; A5a view exists; A7 done as an issue or
  A5-D6 (b) merged. Server registration also needs A7 PR3.

## A8a: mock screens and local harness (one PR, flag off)

- [ ] 1. `ui://academy/session/2.0.0`, pinned digest, budget; 1.0.0 unchanged;
  flag `ACADEMY_MCP_MOCK_APP`.
- [ ] 2. Shared weakest-domain function used by web and view tests.
- [ ] 3. Harness: A7 domain with synthetic fixtures, test-only write tools, a
  controllable clock.
- Tests (proposed, none run):
  - T1 flag off byte-identical to the A5 state; no write tool in production.
  - T2 key recovery over card DOM and every message before finalization.
  - T3 timer: skewed device clock, throttled timers, zero while a save is in
    flight, late answer returns terminal state; no automatic call.
  - T4 remount mid-mock and after expiry; unfinalized expiry shows no score.
  - T5 conflicts with a second client: cache dropped, nothing resent, selections
    equal the server's; an item that becomes withdrawn loses its cached text.
  - T6 unavailable and unknown availability for the two deficit shapes.
  - T7 results parity with the web component, including unanswered (recorded or
    not), withdrawn and ties, with the stated total; withdrawn content not
    shown.
  - T8 keyboard-only full mock, arrow keys write nothing, announcements, 320 px.
  - T9 call count of a full mock; 429 handling.
  - T10 `AppBridge` run in both eras; size; no external reference.

T2, T3, T5 and T7 are shown to fail with their control reverted.

## Not authorized

A8b: deployed card, MCP mock writes or reads, scopes, host pilot.

## Rollback

Turn `ACADEMY_MCP_MOCK_APP` off. No data change.
