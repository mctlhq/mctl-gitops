# Design: issue-711-academy-a8-mock-mcp-app

Pinned: mctl-academy `5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`; PR #730 head
`b8fd235366f24d165547e42bb89255b630bf5236`. "A4", "A5", "A7" are those
proposals. Nothing here is built or tested.

## What blocks, and what remains

| A8 wants | Blocker | Buildable meanwhile |
| --- | --- | --- |
| start, answer, flag, finish in card | A4 D2 (c) | A5a-style local harness only |
| question text in the card | A4 D3 | synthetic fixtures only |
| any deployed grant or read | D1, D4, D5, D11 and A4 activation gates | nothing |
| server results by domain | none beyond A7 | web results from the A7 session |
| read-only in-host results | D1, D3 as A4 defines it | see A8-D2 |

So: **A8a** (local view and harness) is buildable after its dependencies; **A8b**
(deployed card) is NO-GO. #711 cannot meet its acceptance while D2 is (c).

## View

`ui://academy/session/2.0.0`: the A5 session view plus mock screens. It has to be
the same resource family because `academy_get_session` links one view for both
modes. Flag `ACADEMY_MCP_MOCK_APP`, requiring A5's flag, switches the link to
2.0.0; off links 1.0.0. Bridge, state reducer, conflict table (A6), idempotency,
remount "Continue" and authorization clearing are A5's.

Screens:

- Entry: course, question count, time limit, bank size when disclosed, "not an
  official or proctored exam". Availability from A7 `mockAvailability`;
  unavailable shows the deficits. Start needs a second inline activation.
- Question: stem, radio options with the stored selection, Clear, Flag,
  Previous, Next, navigator (disclosure at narrow width, as
  `client/src/exam/components/MockExamScreen.vue:39-53`), timer.
- Finish: counts of unanswered and flagged, "go to first unanswered", inline
  confirm.
- Results: A7 `summary` with totals and domains (`total` = correct + incorrect +
  unanswered, including unanswered items with no recorded attempt, excluding
  `withdrawn`, shown apart); weakest domain by the web rule
  (`client/src/exam/components/MockResultsScreen.vue:49-60`), moved to a shared
  function both use; question review through paged results (10 a page, one call
  per click) with the A4 changed-content projection.
- Expired, not finalized: "time is over, open the web to record the result"
  (A7-D3 keeps MCP reads from finalizing), link only with `openLinks`.
- Replaced or foreign or erased session: A6 table.

## Navigation and calls

Choosing an option selects; "Save answer" submits, so arrow-key movement inside
a radio group never writes. Moving to an unvisited position is one get with
`position`; question text already read is kept in memory. Selection and flag
always come from the latest server snapshot. A7 returns the selected option only
for the current item, so A8 asks for `selectedOptionId` in each `items[]` entry
(A8-D3): with it a revisit costs no call, without it every visit is a get. Any
conflict drops the cache, and a snapshot that marks an item withdrawn drops that
position's cached text at once.

A 30-question mock is about 30 gets and 30 submits plus revisions, results pages
3: under 100 calls an hour, tripled for a legacy session-per-call host. Quick
navigation can approach 60/min per token; a 429 keeps the screen and says busy.
The shared 600/min address limit matters more than for practice (A5 estimate).

## Timer

`remaining = (expiresAt - serverNow) - (performance.now() - receivedAt)`, reset
by every response and re-rendered on visibility change. Network delay makes it
slightly optimistic; the server decides, and an answer sent at zero may return
`session_finished`. Hidden iframes may throttle timers; the display is derived,
not accumulated. No expiry call is automatic (A8-D4). Under (c), even this timer
exists only in the harness.

## Parity with web

Same session, so parity is by construction for data and must still be tested for
presentation: fixtures with answered, unanswered, withdrawn and tied domains run
through the web component and the card reader and must yield equal numbers.
Unanswered is never folded into incorrect. Server position order equals web
domain grouping (A7).

## Size, verification

The session view grows: budget raw at most 61,440 B, gzip -9 at most 16,384 B
(A8-D5), against 40,960/12,288 for A5. Verification: simulated host, official
`AppBridge` in headless Chromium in both eras, keyboard and 320 px. Commercial
hosts, fullscreen display mode, host timer throttling and approval prompts per
call are `NOT_RUN`; fullscreen is used only if a host declares it and is never
required.

## Rollout, rollback, GO/NO-GO

Flag off by default; rollback flips it off and the link returns to 1.0.0; no
migration.

- GO now: independent review.
- GO later, A8a: owner GO on a fresh digest, A5a view and A7 PR1-2 merged, and
  either A7 done as an issue or A5-D6 (b) merged. A7 PR3 is needed only to
  register the new URI in the server; without it the screens stay in the harness.
- NO-GO A8b mock writes: until D2 changes and A4 is amended.
- NO-GO any deployed mock card, read included: until D1 and D3.
- Stop: correctness visible before finalization, the card presenting its own
  clock or memory as the result, a write tool reachable in production.

## Open owner decisions

1. A8-D1 While D2 is (c): (a) wait, (b) build A8a local evidence, (c) deployed
   read-only mock status and results card. Recommend (a) unless A5a has already
   produced useful host evidence; web results from A7 serve learners meanwhile.
2. A8-D2 A summary-only host result (scores per domain, no question ids or
   text) independent of D3. It needs an A4 and A7 amendment, a scope under D1
   and consent copy. Recommend do not add until D1 and D3 are decided, then
   prefer it as the first MCP mock disclosure.
3. A8-D3 `selectedOptionId` in snapshot `items[]`. Recommend yes, as an A7
   amendment; it is the learner's own choice and not a function of the key.
4. A8-D4 At zero: explicit "Show result", or one automatic read. Recommend
   explicit.
5. A8-D5 Size budget above. Recommend adopt, revisit after the first build.
6. A8-D6 Real host mock pilot (a 60 minute run, remount and expiry). Recommend a
   separate GO after A8b gates and the A5-D5 practice pilot.
