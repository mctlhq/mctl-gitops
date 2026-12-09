# Academy A8: mock exam MCP App and results dashboard

## Context

Issue mctlhq/mctl-academy#711 (epic #634, A8) asks for a mock exam card with a
server-authoritative timer, refresh and resume, navigation and flagging, an
explicit reason when a bank is incomplete, no early answers or explanations, a
final result by domain, accessibility, direct tool calls without mandatory model
inference and parity with the web, with no second engine or tool family.

The epic manifest as changed by mctlhq/.github#459 (owner approved 2026-12-05)
makes `a8` depend on `a7` (#710), `a5` (#708) and `a4-mcp` (#746, binding:
mctlhq/.github#460, merged 2026-12-05T17:02Z). `a5` stays open until its
external single-card acceptance, and #746 cannot be completed in full under the
D2 and D3 gates, so `a8` is not ready in the dependency graph today. The MCP
mock read shape, designed in the A7 proposal, is delivered here and needs #746.

It builds on the `issue-707` ("A4"), `issue-708` ("A5") and `issue-710` ("A7")
proposals. A deployed mock card that starts, answers or finishes is **blocked**
by A4 D2 (decided: no scored writes over MCP; the path forward is a submit on a
signed-in, same-origin Academy page). Showing any Academy bank question is
blocked by D3 (decided: written permission, or a separately approved pilot on a
small explicitly licensed set passing the same eligibility and evidence checks,
with fresh consent for further learner data). By A8-D1 (a) nothing is built while
D2 holds unless A5a has produced useful host evidence. The proposal stays
`proposed`.

Evidence is pinned to mctl-academy main
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. The A1 and A3 views are
merged (`server/academy/catalog-widget.html`, `dashboard-widget.html`). The
amendment of 2026-12-08 pins what it adds to mctl-academy
`071c6ad7048602bc3334dfdcb2d2ee7de21d3340` (`design.md`).

## User stories

- AS a connected learner I WANT to sit a mock in one card with the time the
  server holds, move between questions, flag them and see a result by domain.
- AS a learner whose card was remounted or whose time ran out I WANT the server
  state, not what the card remembered.
- AS a learner of a course without a full bank I WANT the reason.

## Acceptance criteria (EARS)

Engine
- THE CARD SHALL use only the session tools of #746 with the A7 extensions; no
  mock tool, no rule, score or timer authority in the view.
- THE SYSTEM SHALL extend the A5 session view as a new resource version; the
  earlier URI stays readable with unchanged bytes.

MCP mock read shape (delivered here, needs #746)
- THE SYSTEM SHALL add to the #746 read tools only the optional `position`
  argument and the A7 mock projections, behind the default-off flag
  `ACADEMY_MCP_MOCK_READ` (exactly `on`, requires `ACADEMY_MCP_SESSION_READ`).
- WHEN an MCP read names a mock past its deadline that is not finalized THE
  SYSTEM SHALL NOT finalize it (A7-D3) and SHALL return it as the A7 policy
  projects it: `status: "finished"`, `finishedReason: "expired"`, `counts`
  without `correct` or `skipped`, and results with `score: null`,
  `finishedAt: null` and no `domains`, so no score, feedback or domain result.
  `status: "finished"` without `counts.correct` is the server's report that the
  mock is not finalized; the read SHALL NOT present it as a recorded result.
- WHILE D3 holds THE SYSTEM SHALL send no Academy question-bank payload over
  this shape without written permission. The only exception is a separately
  approved pilot on a small, explicitly licensed set whose questions pass the
  same eligibility and evidence checks, with fresh consent for any further
  learner data.
- THE SYSTEM SHALL enforce that exception server side with an allowlist of the
  exact pilot question ids, and SHALL fail closed: IF the allowlist is absent,
  empty or unreadable, an item is not on it, an item fails the eligibility or
  evidence checks, or a mock session holds any item outside it, THEN the
  response SHALL carry no bank payload for that item or session.

Timer and recovery
- THE CARD SHALL derive remaining time from `expiresAt` minus `serverNow` of the
  latest response, counted down with a monotonic clock, never from the device
  wall clock.
- WHEN the countdown reaches zero THE CARD SHALL disable answering, say that the
  time shown has run out and offer one explicit "Show result"; it SHALL NOT
  claim a finished result before the server returns one.
- WHEN remounted THE CARD SHALL show no timer or enabled control until a current
  snapshot is read.
- THE CARD SHALL NOT poll.

Disclosure
- UNTIL the server reports the mock finalized (its `counts` carry `correct`)
  THE CARD SHALL show no correctness, score, explanation or inference of them.
- IF a mock is expired but not finalized THEN THE CARD SHALL say the result is
  not yet recorded and show no score.

Availability and results
- IF a course's mock is unavailable THEN THE CARD SHALL say so and show the
  server's reason as the need and eligible count of each domain deficit it
  reports (none for `quota_mismatch`), never the reason code as text, offer
  practice, and offer no mock.
- IF availability cannot be read THEN THE CARD SHALL say unknown.
- WHEN finalized THE CARD SHALL show correct, incorrect, unanswered, withdrawn
  and totals per domain equal to the web results of the same session, where a
  total is correct plus incorrect plus unanswered (unrecorded unanswered
  included, withdrawn excluded), with no pass or fail and no claim of an
  official exam.
- WHEN a snapshot marks an item withdrawn THE CARD SHALL drop any text it
  cached for that position.

Accessibility and calls
- THE CARD SHALL work by keyboard and at 320 px, with the timer not a live
  region, announcements at 10, 5 and 1 minute, a labelled question navigator
  whose state is not colour only, and confirmations inline.
- THE CARD SHALL call tools only on a learner action, one at a time, with no
  model turn required.

## Out of scope

Runtime rules (A7), the session tools and scopes themselves (#746), writes
enablement, new scopes, pass marks, certificates, proctoring, A9-A11, any real
account or host access.
