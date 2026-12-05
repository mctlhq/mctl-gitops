# Academy A8: mock exam MCP App and results dashboard

## Context

Issue mctlhq/mctl-academy#711 (epic #634, roadmap v1.2 / A8) asks for a mock exam
card with a server-authoritative timer, refresh and resume, navigation and
flagging, an explicit reason when a bank is incomplete, no early answers or
explanations, a final result by domain, accessibility, direct tool calls without
mandatory model inference and parity with the web, with no second engine or tool
family. The manifest makes A8 depend on A7 (#710). The owner GO of 2026-12-05
allows research, a proposal that stays `proposed`, and independent review only.

It builds on the `issue-707` ("A4"), `issue-708` ("A5") and `issue-710` ("A7")
proposals. A deployed mock card that starts, answers or finishes is **blocked**
by A4 D2 (no scored MCP writes); showing any question is blocked by D3; every
practice scope by D1.

Evidence is pinned to mctl-academy main
`5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`; view pattern PR #730 head
`b8fd235366f24d165547e42bb89255b630bf5236`.

## User stories

- AS a connected learner I WANT to sit a mock in one card with the time the
  server holds, move between questions, flag them and see a result by domain.
- AS a learner whose card was remounted or whose time ran out I WANT the server
  state, not what the card remembered.
- AS a learner of a course without a full bank I WANT the reason.

## Acceptance criteria (EARS)

Engine
- THE CARD SHALL use only the A4 tools with the A7 extensions; no mock tool, no
  rule, score or timer authority in the view.
- THE SYSTEM SHALL extend the A5 session view as a new resource version; the
  earlier URI stays readable with unchanged bytes.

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
- UNTIL the server reports the mock finalized THE CARD SHALL show no correctness,
  score, explanation or inference of them.
- IF a mock is expired but not finalized THEN THE CARD SHALL say the result is
  not yet recorded and show no score.

Availability and results
- IF a course's mock is unavailable THEN THE CARD SHALL show the server's reason
  and per-domain need and eligible count, offer practice, and offer no mock.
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

Runtime rules (A7), writes enablement, new scopes, pass marks, certificates,
proctoring, A9-A11, any real account or host access.
