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
  Task 5 (A8a, proposed on 2026-12-08) has the task 4 tier of this PR2 gate:
  A5a merged and A7 PR1 merged, because T11 and T16 run on the A7 domain
  harness.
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
  - R2 an MCP read of a mock past its deadline that is not finalized writes
    nothing and discloses no score; it returns `status:"finished"`,
    `finishedReason:"expired"`, `counts` without `correct` or `skipped`, and
    results with `finishedAt:null`, `score:null` and no `domains` (`design.md`,
    MCP mock read shape).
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
and T8 parity after A7 PR2 supplies the server-backed web screens. Task 5
(proposed under the A8-D5 revision of 2026-12-08, in scope only through the
owner GO on this text) after tasks 2 to 4 are merged (mctl-academy#827 for
tasks 2 and 3, #829 for task 4, with their P3 tails in #832, all on `main`) and
that GO, bound to the content digest of this revision. Each start is checked
against Gate 0.3 above and reported with the merged commit it relied on.
Tasks 2 to 4 are done in those PRs. Their boxes stay unticked, as A5's do after
mctl-academy#809; the merged PRs are the record of delivery.

- [ ] 2. `ui://academy/session/2.0.0` view under `tests/`, pinned digest,
  budget; 1.0.0 unchanged.
- [ ] 3. Shared weakest-domain function used by web and view tests.
- [ ] 4. Harness: A7 domain with synthetic fixtures, test-only write tools
  including the mock additions to the deferred MCP write schemas
  (`mode:"mock_exam"`, `clear`, `flag`, `unflag`; design input under D2, see
  `design.md`), a controllable clock.
- Tests (proposed before tasks 2 to 4; they ran in #827, #829 and #832, with
  each status in `tests/session-app/CONFORMANCE.md`):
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

- [ ] 5. View follow-ups deferred for lack of bytes in mctl-academy#827, #829
  and #832, under the revised A8-D5 budget (`design.md`). Line citations in
  this task are at mctl-academy `071c6ad`; bare ones are in
  `tests/session-app/session-widget-2.0.0.html`, where the task works.

  The owner decision of 2026-12-08 on #711 listed eight items. Each lands as
  follows:
  - per-domain deficits on a `mock_unavailable` start: (a);
  - course title on the entry heading: (b);
  - mock wording for an unreadable mock: (c);
  - `viewReceipt` on the remaining mock writes: (h) for the four submit
    actions; start and finish go to "Later and not authorized";
  - the `startMock` `confirmStart` guard: (e);
  - withdrawn stems in the review: (h);
  - the "No weak domain" wording: (h);
  - the `summary.sessionId` checks: (d) for `resultsSpec.ok`, (h) for
    `adopt()`.

  (f) and (g) are not in that list. They were found while it was checked, and
  they are in scope only through the owner GO on this text.

  - (a) A start refused with `mock_unavailable` switches the entry screen to
    its unavailable block (`:1366-1371`). The block is the sentence "A mock
    exam is not available for this course yet." plus one line per domain
    deficit, built from the refusal's top-level `deficits` (as
    `tests/session-app/mock-harness.mjs:133-143` emits them). It offers no mock
    start.
    - The bank-size line and the A7-D7 repeat disclosure (`:1354-1361`) came
      from the earlier course read, so they are dropped with it.
    - The deficit lines are how the card shows the server's reason
      (`requirements.md`, "Availability and results"). `reason` (`deficit`,
      `quota_mismatch` or null) is never shown as text.
    - A refusal with no deficits, as for `quota_mismatch`, shows the sentence
      alone. A malformed refusal keeps the generic text.
  - (b) The entry heading shows, as text, the `title` that `academy_course`
    returns. It shows the course id when the title is missing, empty or not a
    string.
  - (c) An unreadable delivered snapshot with `mode: "mock_exam"` says "The
    mock exam could not be read." The mode chooses only the words.
  - (d) `resultsSpec.ok` refuses a summary whose `sessionId` is not the one
    asked for, for mock and for practice.
  - (e) While the outcome of a mock start is unknown (`S.unknown` holds it):
    - "Start mock exam" and "Yes, start the exam" are disabled;
    - "Not now" cannot bring back an enabled start;
    - `startMock` refuses, leaving Retry with the same key and Reload, as the
      A5 state machine allows.

    This is how the decision's item "the `startMock` `confirmStart` guard" is
    read here. Today `startMock` already requires `S.confirmStart` (`:819`),
    but it sends a new key while a start's outcome is unknown (`:820`), and
    `lost()` leaves `S.confirmStart` set (`:624-633`).
  - (f) Reload from the mock entry reads `{courseId, mode:"mock_exam"}`, not
    the course's practice session; today `reload()` (`:655-658`) sends no
    `mode`. A not-found answer says "No mock exam is open for this course.";
    today `gone()` (`:471-479`) would name a practice session.
  - (g) The course read is refused unless its `id` is the `courseId` asked
    for.
  - (h) Tests only, with no view byte changed. They cover behaviour the view
    already has but that no test fails without:
    - the `adopt()` session check (`:445`, `:455`);
    - no stem for a withdrawn item in the review (`:1146-1147`);
    - both "No weak domain" endings (`:1406`, `:1413-1416`);
    - `viewReceipt` on the four mock submit actions (`:841`).

    `viewReceipt` on the mock start and finish needs a schema change outside
    the view, so it is not here. The A4 deferred schemas carry it only on
    `academy_submit_answer` (issue-707 `design.md:1013-1027`).

  **Budget and pins.**
  - `BUDGET_V2` (`tests/session-app-view-2.test.mjs:20`) moves to raw 65,536
    with gzip 16,384 unchanged.
  - The new view bytes keep the URI `ui://academy/session/2.0.0`. They are
    re-pinned in both places that pin 2.0.0 today:
    `tests/session-app-view-2.test.mjs:19` and
    `tests/session-app-mock-harness.test.mjs:113`.
  - Why the URI is kept: the rule that a changed byte is a new URI version
    protects hosts that may hold a published view. 2.0.0 has never been
    registered or served outside `tests/` (T1), so it is re-pinned in place.
    From its registration on, any change is a new version.
  - The comment at `tests/session-app-view-2.test.mjs:17` and the 2.0.0
    section of `tests/session-app/CONFORMANCE.md` are reworded to state that
    exception.
  - The official `AppBridge` run of T10 is repeated on the new bytes and
    recorded `LOCAL`. Any check in `tests/session-app/appbridge-run.mjs` that
    reads the entry heading is updated for (b).

  **Files task 5 may change:**
  - `tests/session-app/session-widget-2.0.0.html`;
  - `tests/session-app-view-2.test.mjs`;
  - `tests/session-app/CONFORMANCE.md`;
  - test files under `tests/`, `client/src/__tests__/` and `e2e/`.

  No other file. In particular, nothing under `server/`, `shared/`,
  `migrations/`, `scripts/`, `client/src/` outside `__tests__/`, the
  `Dockerfile` or `.github`.

  **Invariants that stay:**
  - The guards of these invariants may be extended, never weakened or
    removed: T1 in `tests/session-app-production-unchanged.test.mjs`, and the
    1.0.0 pins.
  - The view stays under `tests/`.
  - No registration, flag, scope or production change.
  - D2 and D3 are untouched.
  - View 1.0.0 stays byte-identical.
- Tests (proposed, none run). They live in
  `client/src/__tests__/mockSessionWidget.test.ts` (no database) unless
  another file is named:
  - T11 (a), in `mockSessionWidgetHarness.test.ts` on its thin-bank start:
    the deficit lines; no bank-size line or repeat disclosure; no mock start;
    the database unchanged; no call after `academy_start_session`. In this
    file: a malformed refusal keeps the generic text.
  - T12 (b): the title is shown as text; a missing, empty or non-string title
    shows the id.
  - T13 (c): the unreadable-mock cases of T2 expect the mock wording and keep
    their no-leak assertions; the practice wording is unchanged.
  - T14 (d): a summary of another session is unreadable, with no score or
    domain, and Show results is still offered; the same for practice.
  - T15 (e): after a lost confirmed start, whichever start control is
    rendered ("Yes, start the exam", or "Start mock exam" after "Not now") is
    disabled. Retry repeats the first call's arguments, key included, and no
    call has a new key.
  - T16 (f), in `mockSessionWidgetHarness.test.ts` with a practice session
    active:
    - a recorded start whose response is lost reloads into the mock, never
      the practice question, and writes nothing;
    - an unrecorded one says "No mock exam is open for this course."
  - T17 (g): a course result with another `id` shows no numbers, no mock
    start (the practice start may remain), and "That could not be read".
  - T18 (h): each of the four mock submit actions (answer, clear, flag,
    unflag) sends the `viewReceipt` of the last adopted result, and sends none
    when there is no receipt. The stand-in host mints no receipt, so the test
    wraps its result to add the receipt `_meta`.
  - T19 (h): a `session_finished` answer to "More results" that carries
    another session's finished snapshot keeps no summary of either session on
    screen. If this cannot be driven without a view change, it is recorded
    `NOT_RUN` in `CONFORMANCE.md` with the reason, and no view byte is spent on
    it.
  - T20 (h): a results page whose withdrawn item carries a `stem` draws no
    stem for it.
  - T21 (h): the two "No weak domain" endings are asserted exactly:
    - "every scored domain was fully correct." with a denominator;
    - "nothing was scored." without one.

T11 to T21 (T19 unless recorded `NOT_RUN`) are each shown to fail with their
control mutated.

- For T11 to T17, the control is the new behaviour of (a) to (g). For T12,
  that means the heading rendering the course id again.
- For T13 and T18 to T21, the control is an existing view line, mutated in a
  scratch copy only:
  - T13: the refusal of `skipped` in the counts and of `correct` before a mock
    is finished (`:287`, `:289`);
  - T18: the `viewReceipt` assignment at `:841`, removed;
  - T19: the `sessionId` comparison at `:445`, removed;
  - T20: the `status !== "withdrawn"` condition at `:1146`, removed;
  - T21: the two endings at `:1406`, swapped.

## Later and not authorized

- Server registration of view 2.0.0 behind `ACADEMY_MCP_MOCK_APP`: only after
  the A5 view 1.0.0 is itself registered on the #746 read mount (A5's later,
  gated step) and PR1 is merged, with a new task list and approval.
- A8b: deployed card, MCP mock writes, activation of the mock read shape,
  scopes, host pilot (A8-D6).
- `viewReceipt` on the mock start and finish: only with an amendment of the A4
  deferred write schemas (issue-707 `design.md:1013-1027`), under D2.

## Rollback

Turn `ACADEMY_MCP_MOCK_READ` off; PR2 ships nothing to production. No data
change.
