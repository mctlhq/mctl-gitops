# Academy A3: personal learning dashboard and progress MCP App

## Context

Issue mctlhq/mctl-academy#706 (epic #634, roadmap v1.2 / A3, manifest
`mctlhq/.github` `roadmap/epics/academy-mcp-first.yaml`) asks for a personal
dashboard in chat that reuses `academy_get_progress` and the canonical progress
projection, with "compact dashboard/mistakes/recommendation tools only if
justified", a read-only UI, no new write scopes and exact web/MCP parity. The
owner GO of 2026-12-05 (comment on #634) puts A3 through the full cycle: read
scope only.

Evidence is pinned to mctl-academy main
`b52500b15219a04affd188068d96b7eefc46e7fb` (release 0.1.124, the image in
`labs`). The anonymous catalogue view that this proposal copies is mctl-academy
PR #730, open, head `579a898c1cc64f1767c5180d3ace5a998982eca9`.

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
- THE CARD SHALL show no cross-course total or other figure that the web
  dashboard does not define.
- THE CARD SHALL state that counts cover attempts recorded on the server and
  are not exam readiness.

Fail closed
- IF a result is an error, is declined, times out (10 s), lacks a required
  field, breaks a count invariant or names another course than requested THEN
  THE CARD SHALL show that course as unreadable or not loaded, never as zero and
  never with an earlier value presented as current.
- IF a result carries no recommendation `_meta` THEN THE CARD SHALL show no
  recommendation, and SHALL NOT claim that everything is solved.

Load
- WHEN the card mounts THE CARD SHALL render the delivered result and call no
  tool.
- THE CARD SHALL call tools only on a learner activation, at most one call in
  flight, with no automatic retry, and at most 10 progress calls per
  activation; a batch SHALL stop at its first failure.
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

- A2 #705 (open). The manifest declares `a3 dependsOn a2`. Implementation and
  activation follow A2, unless the owner waives that.
- External dependencies #672 and #666 are closed.
- PR #730 should merge first (shared view pattern, `package.json` test list).

## GO / NO-GO

GO for one bounded implementation PR after approval of this proposal. NO-GO for
flag-on until: tests green, independent review without P1/P2, flag-off deploy
smoke PASS, and the owner's activation GO (open question 2).
