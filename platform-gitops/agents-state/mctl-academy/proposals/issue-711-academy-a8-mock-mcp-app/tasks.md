# Tasks: issue-711-academy-a8-mock-mcp-app

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A8-D1..D6 are
  recorded in `design.md`.)
- [ ] 0.3 Manifest dependencies done: A7 (#710), A5 (#708) and `a4-mcp` (#746),
  or changed by the owner in the manifest.
- [ ] 0.4 A8-D1: D2 changed, or the owner has accepted A5a host evidence as
  useful.

## PR1: MCP mock read shape (moved from A7; needs #746; flag off)

- [ ] 1. Optional `position` and the mock projections on the #746 read tools;
  no finalization on read; no mutation tool.
- Tests (proposed, none run):
  - R1 key recovery and IDOR over MCP, text, `structuredContent`, `_meta`.
  - R2 an MCP read of an expired mock writes nothing and discloses no score.
  - R3 flag off byte-identical; no mutation tool listed.

R1 and R2 are shown to fail with their control reverted.

## PR2: A8a mock screens and local harness (flag off)

- [ ] 2. `ui://academy/session/2.0.0`, pinned digest, budget; 1.0.0 unchanged;
  flag `ACADEMY_MCP_MOCK_APP`; server registration only on the #746 read mount
  with PR1.
- [ ] 3. Shared weakest-domain function used by web and view tests.
- [ ] 4. Harness: A7 domain with synthetic fixtures, test-only write tools, a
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

A8b: deployed card, MCP mock writes, activation of the mock read shape, scopes,
host pilot (A8-D6).

## Rollback

Turn `ACADEMY_MCP_MOCK_APP` and the mock read shape flag off. No data change.
