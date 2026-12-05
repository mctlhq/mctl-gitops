# Design: issue-706-academy-a3-personal-dashboard

All `file:line` references are at mctl-academy
`b52500b15219a04affd188068d96b7eefc46e7fb`.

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
- Read: `server/db.mjs:259-306`, one row per scope question, tie-break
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
   mounted with it, one line `[mcp] dashboard view: on`. The heartbeat
   (`server/academy/runtime-report.mjs`) is unchanged: Promtail rules match its
   shape.

Deviation from #730 on purpose: `ACADEMY_MCP_APPS` without `ACADEMY_MCP`
refuses to boot. Here a refusal would make runbook step 1 (AUTH off,
`docs/mcp-release-runbook.md:30`) crash-loop the new pod while the old one keeps
serving with AUTH on. Inert is the fail-closed choice.

The two flags are independent. Catalogue tools on `/mcp/me` get no `_meta`.

## The view

Bridge as `catalog-widget.html` of #730: `ui/initialize` `2026-01-26` with a
timeout, `event.source === window.parent`, ping, teardown, theme, size,
`textContent` only, one `tools/call` per activation, a turn counter that drops
late answers, host notifications ignored after the learner navigates.

Screens:
- Course: title, solved percent, solved/total, unseen, open mistakes, accuracy,
  per domain solved and open mistakes, "Recommended next" or "All published
  questions solved" (only if `domainId` is `null`, total > 0 and correct equals
  total), time the card received the numbers, Refresh, All courses.
- All courses: the catalogue list. Each available course shows its numbers if
  read in this card, else "Not loaded". Unavailable courses show "Coming soon"
  and are never called. "All courses" makes the `academy_catalog` call if
  needed; "Load progress" then reads missing courses one by one, at most 10 per
  activation, in catalogue order. No cross-course sum.
- Error: fixed texts. `not_found` is distinct; everything else is "Progress
  could not be read. The service may be busy, or this app may need to be
  reconnected." with a manual retry.
- Busy: buttons disabled, `role="status"` text, focus moves to the new heading
  after learner navigation.

Strict reader (superset of `progress-widget.html:165-189`): all totals are
non-negative integers; per domain `0 <= correct <= attempted <= total`,
`unseen = total - attempted`, string `domainTitle`, slug `domainId`; domain sums
equal `totalBankQuestions`, `totalAttempted`, `totalCorrect`; the sum of
`attempted - correct` equals `totalMistakes`; `scope` equals
`server_recorded_attempts`; a `_meta` course id, when present, equals the one
requested. The recommendation is shown only if it names a domain in the result.

Refresh drops the course's cached value before calling. State lives in iframe
memory only. After a remount the card renders the originating result and
nothing else.

Links (only with `openLinks`, ids matching the slug pattern, fixed origin
`https://academy.mctl.ai`): `/dashboard?course=<id>`,
`/mistakes?course=<id>`, `/practice?course=<id>&domain=<domainId>`.

## Load budget

Requests per card, per access token (limit 60/min):

| Action | Calls | If the host opens a legacy session per call (x3) |
| --- | --- | --- |
| Mount / remount | 0 tool calls (1 `resources/read`) | up to 3 |
| Open one course | 1 | 3 |
| All courses + Load progress, 7 courses, one already read | 7 | 21 |
| Worst case per activation (10 courses + catalogue) | 11 | 33 |

Per IP (600/min, shared by a vendor's egress): about 28 such 7-call loads a
minute in the x3 case, about 85 otherwise. Database: each call is one verify
statement on the auth pool and one bounded read on the app pool (the index guard
is cached 30 s); with one call in flight per card, 7 courses never hold more
than one connection of either pool. No limit, pool or role value changes.

## Compatibility, rollout, rollback

- Existing grants: same scope, resource and tools; no re-consent. This is the
  A3 re-consent strategy: none for a read-only view (A1 conformance notes agree).
- Hosts may cache tool metadata: after flag-on an old host keeps drawing the old
  view (still served). After flag-off, a host holding the new URI gets
  resource-not-found and shows the text answer; a connector refresh fixes it.
- Rollout: merge, release, deploy with flag unset, smoke `/mcp` and `/mcp/me`;
  gitops PR `ACADEMY_MCP_DASHBOARD: "on"` (quoted); read-only check in Claude
  and ChatGPT: render, open another course, load all, compare with the web
  Progress page of the same account after a sync.
- Roll back (gitops PR to `"off"`) on: card error for a successful tool call,
  a parity mismatch, broken text answers, new 429 or `progress_unavailable`.
  An isolation violation: flag and AUTH rollback and HOLD of the owner's goal.
- No migration, so image rollback is free; older images ignore the variable.

## Risks and limits

- In-card `tools/call` on the personal endpoint is NOT_RUN in every host; the
  progress view has never called a tool. The design degrades without it.
- Hosts may strip result `_meta` from app-initiated calls: then no
  recommendation, by design.
- Parity is with the web after sync. Device-only rows (pre-#208, refused by the
  server) show on that device only (`progressStore.ts:55-64`,
  `progressParity.test.ts`). A stale cached SPA may hold another bundle.
- Cached rows can age while the learner practises on the web; each shows when it
  was read.
- If the learner reconnects the connector as another account while a card is
  mounted, already loaded rows may sit beside newly read ones until Refresh or
  remount. No call can reach an account other than the token's.
- The web link opens whatever account the browser is signed in to.
- PR #731 changes `GET /api/attempts`; rebase and keep T14 green.

## Open questions (owner)

1. Waive or keep `a3 dependsOn a2` for implementation and flag-on?
2. #706 asks for a "separate personal pilot activation GO". Does the 2026-12-05
   GO cover turning `ACADEMY_MCP_DASHBOARD` on, or is a new one needed?
3. Confirm that an opt-in all-courses list, read one course per call, is within
   the consent sentence "for one course at a time". This design changes no copy.
