# Tasks: issue-711-academy-a8-mock-mcp-app

HOLD. Research proposal in `status: proposed`. Nothing below may start without an
owner GO bound to a fresh content digest. No DevLoop, deploy, flag, scope or
account action is authorized by this file.

## Gate 0

- [ ] 0.1 Independent review of the amended proposal; P1/P2 resolved.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A8-D1..D6 are
  recorded in `design.md`.)
- [ ] 0.3 Manifest dependencies done: A7 (#710), A5 (#708) and `a4-mcp` (#746),
  or changed by the owner in the manifest. This gate applies unchanged to PR1.
  For PR2 (A8a, tasks 2 to 4) the owner changed it on 2026-12-07 (decision
  recorded on #711) to: A5a merged (mctl-academy#809 and the A6 web milestone
  #810, both on `main`), and for task 4 and its tests A7 PR1 (the A7 domain)
  merged on GitHub. Tasks 2 and 3 need no A7 code. Checked on GitHub at the
  time of each start, not from a local checkout. The manifest follows in the
  same decision (a separate `a8a` item; `a8` keeps its dependencies for PR1).
- [ ] 0.4 A8-D1: D2 changed, or the owner has accepted A5a host evidence as
  useful. For PR2 (A8a) the owner accepted, on 2026-12-07, the local A5a
  evidence as useful for this gate: the official `AppBridge` run in both
  protocol eras (18 of 18), the reference host stand-in suite and the local
  latency run, with every commercial-host row `NOT_RUN`
  (`tests/session-app/CONFORMANCE.md`). That is an acceptance of local
  evidence only: it is not host evidence from a commercial host, it does not
  change D2, and it does not cover PR1, a deployed card, MCP writes or a host
  pilot, which keep their gates.

## PR1: MCP mock read shape (moved from A7; needs #746; flag off)

- [ ] 1. Optional `position` and the mock projections on the #746 read tools,
  behind `ACADEMY_MCP_MOCK_READ`; no finalization on read; no mutation tool;
  the D3 allowlist filter of exact pilot question ids, fail closed.
- Tests (proposed, none run):
  - R1 key recovery and IDOR over MCP, text, `structuredContent`, `_meta`.
  - R2 an MCP read of an expired mock writes nothing and discloses no score.
  - R3 flag off byte-identical; no mutation tool listed.
  - R4 D3 filter: an unlisted item, a mock holding one unlisted item, a listed
    item no longer eligible, and an absent, empty or unreadable allowlist return
    no stem, option, explanation or excerpt; a fully listed eligible fixture is
    served. Must go red with the filter removed.
  - R5 with `ACADEMY_MCP_SESSION_READ` on: (1) `ACADEMY_MCP_MOCK_READ` off and
    `ACADEMY_MOCK_SESSIONS` on; (2)
    `ACADEMY_MCP_MOCK_READ` on and `ACADEMY_MOCK_SESSIONS` off. In both, every read
    that names a seeded mock row (by `sessionId`, or by course with
    `mode:"mock_exam"`) answers `mode_not_available`, no snapshot, item, score or
    excerpt, and writes nothing; a practice row is served as before. (3) Both on:
    the same reads return the mock snapshot, with no bank payload unless the R4
    allowlist covers it.

R1, R2, R4 and R5 are shown to fail with their control reverted.

## PR2: A8a mock screens and local harness (test-only)

Start order (owner decision 2026-12-07): tasks 2 and 3 first (the pinned view
and the shared function need no A7 code); task 4 and the tests that need the A7
domain (T3 to T7, T9) after A7 PR1 is merged; the web-component half of T7
and T8 parity after A7 PR2 supplies the server-backed web screens. Each start
is checked against Gate 0.3 above and reported with the merged commit it
relied on.

- [ ] 2. `ui://academy/session/2.0.0` view under `tests/`, pinned digest,
  budget; 1.0.0 unchanged.
- [ ] 3. Shared weakest-domain function used by web and view tests.
- [ ] 4. Harness: A7 domain with synthetic fixtures, test-only write tools
  including the mock additions to the deferred MCP write schemas
  (`mode:"mock_exam"`, `clear`, `flag`, `unflag`; design input under D2, see
  `design.md`), a controllable clock.
- Tests (proposed, none run):
  - T1 production endpoints byte-identical to the base; no view registered and
    no write tool in production.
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

## Later and not authorized

- Server registration of view 2.0.0 behind `ACADEMY_MCP_MOCK_APP`: only after
  the A5 view 1.0.0 is itself registered on the #746 read mount (A5's later,
  gated step) and PR1 is merged, with a new task list and approval.
- A8b: deployed card, MCP mock writes, activation of the mock read shape,
  scopes, host pilot (A8-D6).

## Rollback

Turn `ACADEMY_MCP_MOCK_READ` off; PR2 ships nothing to production. No data
change.
