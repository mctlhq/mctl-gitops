# Design: issue-706-academy-a3-personal-dashboard

All `file:line` references are at mctl-academy
`5dc6c7807bdae8be9054507ffdf09810a4816e06`.

## Current state

- Transport `server/academy/mcp-me.mjs`: guards then bearer (`:119-169`), per-IP
  limit before any database read (`:134-139`), per-token limit keyed by the
  access-token row id (`:171-177`), Authorization stripped (`:181`).
  Registration (`:233-243`): catalogue tools without a view, progress widget,
  progress tool. Limits: 600/min per IP, 60/min per token
  (`server/academy/mcp-auth.mjs:46-51`), in memory.
- Identity: `server/academy/bearer.mjs:56-75` joins `user.id = token.userId`,
  requires an unrevoked token, enabled client, live consent with
  `academy:progress.read`; one statement per request, no cache. `:114` is the
  only source of `userId`. `subjectSource: "user.id"`, `emailMatching: false`
  (`mcp-auth.mjs:57-58`). The web uses the same id
  (`server/routes/attempts.mjs:70,82`). No linking change is needed.
- Tool `server/academy/progress-tool.mjs`: strict input (`:23`), identity then
  scope then index guard then bounded read then shape check (`:91-124`), typed
  errors, stats (`:126`), course name in view-only `_meta` (`:127-132`).
- Read: `server/db.mjs:322-369`, one row per scope question, tie-break
  `attempted_at DESC, id DESC`. Pools 6 app + 4 auth, 5 s connect timeout
  (`server/db-pool.mjs:16`); role `connectionLimit: 30` in mctl-gitops
  `platform-gitops/infra-components/data/cnpg/shared/cluster.yaml:370-372`.
- Denominator: eligible bundle only (`server/academy/catalog.mjs:84-100,186`),
  so retired and unknown rows are excluded.
- Projection: `shared/progress.mjs:21-30` (latest), `:69-139` (stats). The web
  wraps it (`client/src/services/progressStore.ts:646-652`).
- Web deep links: the router accepts `?course=<id>` on any route and selects
  the course if available (`client/src/router/index.ts:59-69`).
- Consent: "counts only ... overall and per domain, for one course at a time"
  (`client/src/content/consentCopy.ts:8-12`), mirrored in `PRIVACY.md:61-62`.
- Existing proof: `tests/academy-mcp-progress.test.mjs` T10 (isolation, `:443`,
  `:470`, `:512`), T12 (ties, `:533`), T13 (retired, `:573`), T14 (web parity
  fixture, `:587`, replayed by
  `client/src/services/__tests__/progressParity.test.ts`), T-e2e revoke (`:600`).
- Flags in `labs`: `ACADEMY_MCP`, `ACADEMY_MCP_AUTH`, `ACADEMY_MCP_CIMD` all
  `"on"` (`platform-gitops/services/labs/mctl-academy/values.yaml`).

## Why no new tool

The roadmap text (#634, AMEND-1) reads "public tools remain academy_catalog
(landing/catalog UI), academy_course; no academy_dashboard", and v1.2 repeats
"No academy_dashboard" in its A1 paragraph. Position: those sentences bind the
public surface; they do not by themselves forbid a personal tool. #706 does,
unless one is justified. None is:

| Candidate | Existing source | Verdict |
| --- | --- | --- |
| dashboard (all courses) | `academy_catalog` + one `academy_get_progress` per course | 7 courses today, opt-in, fits the limits below. A tool would only save calls |
| mistakes | `attempted - correct` per domain; `totalMistakes` | Counts need no tool. A question list would disclose ids or stems and break the consent text |
| recommendation | pure function of progress counts and public mock weights | Computed server-side into view `_meta` of the same result; the model can already reason from the counts |

Reconsider an aggregate read only if A2/A3 live evidence shows hosts without
in-card calls where a cross-course answer is needed, or measured 429s.

## Proposed solution

1. `shared/progress.mjs`: add `recommendDomain(domainProgress, weights)`
   (`.d.mts` too), the exact rule of `DashboardScreen.vue:33-45`, returning a
   domain or `null`. `DashboardScreen.vue` calls it; behaviour unchanged.
2. `server/academy/dashboard-widget.mjs` + `dashboard-widget.html`:
   `DASHBOARD_APP_URI = "ui://academy/dashboard/1.0.0"`, MIME
   `text/html;profile=mcp-app`, `UI_META` with `prefersBorder` and empty
   `connectDomains`, `resourceDomains`, `frameDomains`, `baseUriDomains`, the
   pattern of `server/academy/catalog-widget.mjs` in #730. Immutable: any byte
   change takes a new version.
3. `progress-tool.mjs`: `registerProgressTool(..., { dashboard })`. With it, the
   tool's `_meta.ui.resourceUri` is the new URI and the success result gains
   `_meta["ai.mctl.academy/recommendation"]`, computed from `stats` and
   `catalog.getCourse(courseId).domains[].weight`. Without it, untouched.
4. `mcp-me.mjs` / `app.mjs`: `mountPersonalMcp` takes `dashboard`
   (`ACADEMY_MCP_DASHBOARD === "on"`) and then also registers the new resource.
   When the flag is on and the mount did not happen, `app.mjs` logs
   `[boot] ACADEMY_MCP_DASHBOARD=on ignored: /mcp/me is not mounted`. When
   mounted with it, one line `[mcp] dashboard view: on`. That boot line is the
   evidence of the flag in a deployed pod: the heartbeat
   (`server/academy/runtime-report.mjs`) is unchanged because Promtail rules
   match its shape, and a smoke without a token cannot see `/mcp/me`.

Deviation from #730 on purpose: `ACADEMY_MCP_APPS` without `ACADEMY_MCP`
refuses to boot. Here a refusal would make runbook step 1 (AUTH off,
`docs/mcp-release-runbook.md:30`) crash-loop the new pod while the old one keeps
serving with AUTH on. Inert is the fail-closed choice, with a precedent:
`ACADEMY_MCP_CIMD=on` is already inert with AUTH off
(`server/academy/mcp-auth.mjs:12-13,161-162,195`).

The two flags are independent. Catalogue tools on `/mcp/me` get no `_meta`.

## The view

Bridge as `catalog-widget.html` of #730: `ui/initialize` `2026-01-26` with a
10 s timeout, 30 s per `tools/call`, 10 s wait for the originating result,
`event.source === window.parent`, ping, teardown, theme, size, `textContent`
only, one call in flight, a turn counter that drops late answers, host
notifications ignored after the learner navigates. Each in-card call is bound to
its requested course by the JSON-RPC id, so it needs no course `_meta`.

Screens:
- Course: title, solved percent, solved/total, unseen, open mistakes, accuracy,
  per domain solved and open mistakes, "Recommended next" or "All published
  questions solved" (only if `domainId` is `null`, total > 0 and correct equals
  total), time the card received the numbers, Refresh, All courses.
- All courses: the catalogue list. Each available course shows its numbers if
  read in this card, else "Not loaded". Unavailable courses show "Coming soon"
  and are never called. "All courses" makes the one `academy_catalog` call if
  needed. The button "Read progress for all N available courses" (above 10:
  "for the first 10 of N") first clears every read row, then reads them one by
  one in catalogue order. No cross-course sum.
- No result after the 10 s wait (remount): only "All courses", if
  `serverTools`.
- Error: fixed texts. `not_found` is distinct; everything else is "Progress
  could not be read. The service may be busy, or this app may need to be
  reconnected." with a manual retry.
- Busy: buttons disabled, `role="status"` text, focus moves to the new heading
  after learner navigation.

Strict reader (superset of `progress-widget.html:165-189`): all totals are
non-negative integers; `totalUnseen == totalBankQuestions - totalAttempted`; per
domain `0 <= correctQuestions <= attemptedQuestions <= totalQuestions`,
`unseenQuestions == totalQuestions - attemptedQuestions`, string `domainTitle`,
slug `domainId`; domain sums equal `totalBankQuestions`, `totalAttempted`, `totalCorrect`; the sum of
`attempted - correct` equals `totalMistakes`; `scope` equals
`server_recorded_attempts`; a `_meta` course id, when present, equals the one
requested. The recommendation is shown only if it names a domain in the result.

Refresh drops the course's cached value before calling. A `not_found` marks that
course only; any other failure (typed error, rejected or timed-out call,
unreadable result, course mismatch) drops every read row. State lives in iframe
memory only. After a remount the card renders the originating result and
nothing else.

`structuredContent` carries no course id. If the host strips `_meta` and sends
no tool input, the originating card shows numbers without course name, Refresh,
recommendation or links.

Links (only with `openLinks`, ids matching the slug pattern, fixed origin
`https://academy.mctl.ai`): `/dashboard?course=<id>`,
`/mistakes?course=<id>`, `/practice?course=<id>&domain=<domainId>`.

## Load budget

Requests per card, per access token (limit 60/min):

| Click | Tool calls | If the host opens a legacy session per call (x3) |
| --- | --- | --- |
| Mount / remount | 0 (1 `resources/read`) | up to 3 |
| Open one course, or Refresh | 1 | 3 |
| All courses | 1 catalogue (0 if held) | 3 |
| Load progress, 7 courses | 7 | 21 |
| Load progress, cap | 10 | 30 |

Per IP (600/min, shared by a vendor's egress): about 28 seven-course loads a
minute in the x3 case, about 85 otherwise. Database: each call is one verify
statement on the auth pool and one bounded read on the app pool (the index guard
is cached 30 s), and the card waits for one call at a time. After its 30 s
timeout the server may still be working on the abandoned request, so a manual
retry can overlap it; the pools queue it (5 s connect timeout). No limit, pool
or role value changes.

## Compatibility, rollout, rollback

- Existing grants: same scope, resource and tools; no re-consent. This is the
  A3 re-consent strategy: none for a read-only view (A1 conformance notes agree).
- Hosts may cache tool metadata: after flag-on an old host keeps drawing the old
  view (still served). After flag-off, a host holding the new URI is expected to
  get resource-not-found and fall back to the text answer until a connector
  refresh; that behaviour is NOT_RUN in every host.
- Rollout (A2 evidence recorded first): merge, release, deploy with flag unset,
  smoke `/mcp` and `/mcp/me`; gitops PR `ACADEMY_MCP_DASHBOARD: "on"` (quoted);
  confirm the boot line; read-only check in Claude and ChatGPT: render, open
  another course, load all, compare with the web Progress page of the same
  account in a fresh browser profile after its sync.
- Roll back (gitops PR to `"off"`) on: card error for a successful tool call,
  a parity mismatch, broken text answers, new 429 or `progress_unavailable`.
  An isolation violation: flag and AUTH rollback and HOLD of the owner's goal.
- No migration, so image rollback is free; older images ignore the variable.

## Parity exceptions

The card shows server rows. A device's web numbers may differ because
`syncFromServer` only adds rows (`client/src/services/progressStore.ts:426-542`):

- history cleared elsewhere: a second device keeps its rows;
- unsent local rows: failed POSTs, and guest answers not yet backfilled;
- rows the server refused (`serverRejected`) or recorded before #208 (no
  `optionId`), which never leave the device (`:47-64`, `:516`);
- clock skew: a server row is added only if strictly newer than the device's
  own latest row for that question (`:493-496`);
- a stale cached SPA may hold another eligible bundle.

So the live comparison uses a fresh browser profile.

## Risks and limits

- In-card `tools/call` on the personal endpoint is NOT_RUN in every host; the
  progress view has never called a tool. The design degrades without it.
- Hosts may strip result `_meta`: then no recommendation, by design.
- Rows read in a card can age while the learner practises on the web; each shows
  when it was read.
- If the learner reconnects the connector as another account while a card is
  mounted and no call fails, a single course opened afterwards may sit beside
  rows read earlier, until "Load progress" or a remount clears them. No call can
  reach an account other than the token's.
- The web link opens whatever account the browser is signed in to.
- PR #731 (in the pinned revision) changed the web's `GET /api/attempts` read,
  not the tool's; T14 must stay green.

## Open questions

None. Owner decisions are covered by the GO of 2026-12-05; the A2 dependency
stays as the manifest declares it.
