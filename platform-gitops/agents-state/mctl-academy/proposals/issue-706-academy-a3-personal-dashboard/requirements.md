# Academy A3: personal learning dashboard and progress MCP App

## Context

Issue mctlhq/mctl-academy#706 (epic #634, roadmap v1.2 / A3, manifest
`mctlhq/.github` `roadmap/epics/academy-mcp-first.yaml`) asks for a personal
dashboard in chat that reuses `academy_get_progress` and the canonical progress
projection, with "compact dashboard/mistakes/recommendation tools only if
justified", a read-only UI, no new write scopes and exact web/MCP parity. The
owner GO of 2026-12-05 (comment on #634, 00:59:32Z) puts A3 through the full
cycle, read scope only: implementation in a working session (as for #730) and
flag activation after tests, review and smoke PASS, which includes the
"separate personal pilot activation GO" named in #706.

Evidence is pinned to mctl-academy main
`5dc6c7807bdae8be9054507ffdf09810a4816e06` (after PR #731; `labs` runs image
0.1.124). The anonymous catalogue view that this proposal copies is mctl-academy
PR #730, open, head `819bf5557700795664adc5fb9a7c5112d68e4a23`.

Today `/mcp/me` serves three tools and one view: `academy_get_progress` draws
`ui://mctl-academy/progress`, a single-course card that never calls a tool
(`server/academy/progress-widget.mjs:10-36`,
`server/academy/progress-widget.html`). It has no per-domain mistakes, no
recommendation and no way to see another course.

## Decision on tools

No new tool. No `academy_dashboard`, `academy_review_mistakes` or
`academy_recommend`. The card is built over the existing `academy_catalog` and
`academy_get_progress`. See design.md, "Why no new tool".

## User stories

- AS a connected learner I WANT one card with my progress, open mistakes per
  domain and the same "Recommended next" domain as the website SO THAT chat and
  web agree.
- AS a connected learner I WANT to open another course, or all of them, from
  the card SO THAT I need no further model turn.
- AS a learner in a host without MCP Apps I WANT the same tool results as today.
- AS the owner I WANT this behind a default-off flag, with no new scope, consent
  text change or data disclosure, SO THAT existing grants keep working.

## Acceptance criteria (EARS)

Flag
- WHILE `ACADEMY_MCP_DASHBOARD` is not exactly `on` THE SYSTEM SHALL serve
  `/mcp/me` and `/mcp` byte-identically to the base revision of the
  implementation PR: same `tools/list`, `resources/list`, `resources/read` and
  tool results, in both protocol eras.
- WHILE the flag is `on` and `/mcp/me` is mounted THE SYSTEM SHALL link
  `academy_get_progress` to `ui://academy/dashboard/1.0.0`, keep
  `ui://mctl-academy/progress` listed and readable with unchanged bytes, and
  keep exactly the same three tools, input schemas and annotations.
- IF the flag is `on` AND `/mcp/me` is not mounted (`ACADEMY_MCP_AUTH` not
  `on`) THEN THE SYSTEM SHALL boot, serve nothing new and log one fixed warning
  line, so that the emergency AUTH-off rollback can never fail to boot.

Identity and authorization
- THE SYSTEM SHALL take the learner only from the verified token row
  (`authInfo.extra.userId`) and SHALL keep the progress input strict, with
  `courseId` as its only field.
- THE SYSTEM SHALL add no scope, no write tool, no route, no OAuth client rule,
  no consent or PRIVACY text change and no migration.
- WHEN a grant is revoked or the account is deleted THE SYSTEM SHALL refuse the
  card's next call; the card SHALL show an error for it and no number for it.

Disclosure
- THE SYSTEM SHALL disclose no question id, stem, option, answer, explanation,
  source, attempt timestamp or account field. Per-domain mistakes are
  `attemptedQuestions - correctQuestions`, derived in the card from counts
  already returned.
- WHILE the flag is `on` THE SYSTEM SHALL leave `content` and
  `structuredContent` of `academy_get_progress` byte-identical and add only the
  view-facing `_meta["ai.mctl.academy/recommendation"] = { domainId }`
  (`domainId` a domain of the course, or `null` when every domain is solved).
  The text path does not carry the recommendation. Result `_meta` is sent to the
  app; the MCP Apps spec calls it not intended for model context, which is not a
  guarantee about a host.
- THE CARD SHALL NOT call `ui/update-model-context`, `ui/message`, any storage
  API or any tool other than `academy_catalog` and `academy_get_progress`.

Parity
- THE SYSTEM SHALL compute counts only with `calculateProgressStats` over the
  eligible bundle scope, as today (`server/academy/progress-tool.mjs:95-126`).
- THE SYSTEM SHALL compute the recommendation with one function in
  `shared/progress.mjs` that the web dashboard also uses: domains with
  `correct < total`, ordered by `correct/total` ascending, then mock weight
  descending, then `domainId`
  (`client/src/dashboard/DashboardScreen.vue:33-45`).
- THE CARD SHALL show only figures that the web dashboard shows or that are
  directly derivable from one result (per-domain open mistakes), and no
  cross-course total.
- THE CARD SHALL state that counts cover attempts recorded on the server and
  are not exam readiness.
- Parity means: equal to the web dashboard on a fresh browser profile after one
  successful sync, with the same bundle. The known device-side exceptions are
  listed in design.md, "Parity exceptions".

Fail closed
- IF a result is an error, is declined, times out (30 s), lacks a required
  field, breaks a count invariant or names another course than requested THEN
  THE CARD SHALL show that course as unreadable or not loaded, never as zero and
  never with an earlier value presented as current.
- WHEN any call fails for a reason other than the typed `not_found` THE CARD
  SHALL drop every previously read course, so that rows of another account or of
  a withdrawn grant do not stay beside the failure.
- IF a result carries no recommendation `_meta` THEN THE CARD SHALL show no
  recommendation, and SHALL NOT claim that everything is solved.
- IF the originating result names its course in neither `_meta` nor tool input
  (`structuredContent` carries no course id) THEN THE CARD SHALL show its
  numbers without a course name, Refresh or links.

Load
- WHEN the card mounts THE CARD SHALL render the delivered result and call no
  tool. IF no result arrives within the 10 s wait THEN, with `serverTools`, THE
  CARD SHALL offer "All courses" and still call nothing by itself.
- THE CARD SHALL call tools only on an explicit learner click, with at most one
  call in flight and no automatic retry. One click makes one tool call, except
  "Load progress", which makes at most 10 sequential progress calls.
- THE "Load progress" BUTTON SHALL say that it reads every available course (or,
  above 10, the first 10 of N). Each click SHALL clear previously read rows and
  read all of those courses again. The batch SHALL stop at its first failure.
- THE SYSTEM SHALL add no aggregate endpoint, tool or cross-course total. On
  these three conditions (explicit click, button says what it reads, no
  aggregate) the list is within the consent sentence "for one course at a time".
- THE SYSTEM SHALL leave rate limits, request guards, pool sizes and role
  limits unchanged.

View
- THE VIEW SHALL be one hand-written self-contained HTML document with empty
  CSP allowlists, no external reference, no `innerHTML`, raw size at most
  40,960 B and gzip -9 at most 12,288 B, its SHA-256 pinned to its URI.
- IF the host does not declare `serverTools` THEN THE CARD SHALL show the
  single delivered course with mistakes and recommendation and no in-card
  navigation. IF it does not declare `openLinks` THEN no link button is shown.

## Out of scope

Writes, sessions and practice in chat (A4/A5), any list of missed questions,
study streak or history over time, a view on the anonymous `/mcp` (A1), host
matrix work (A2), `GET /api/attempts` cost (#675, PR #731), client registration,
marketplace submission.

## Dependencies

- A2 #705 (open). The manifest declares `a3 dependsOn a2`, and it stays: merge
  and flag-on follow recorded A2 evidence.
- External dependencies #672 and #666 are closed.
- PR #730 merges first (shared view pattern, `ACADEMY_MCP_APPS`, test list).

## GO / NO-GO

GO for one bounded implementation PR in a working session. NO-GO for merge until
A2 evidence is recorded, tests and CI are green and an independent review has no
P1/P2. NO-GO for flag-on until, in addition, the flag-off deploy smoke passes.
No further owner GO is needed for these steps (owner GO of 2026-12-05).
