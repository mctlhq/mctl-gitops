# Design: issue-921-p1-academy-phase-3-adaptive-learning-exp

Verdict: **READY_FOR_INDEPENDENT_REVIEW** (design only; no code change, PR,
flag change or rollout is authorized by this document).

## Current state

Source pin: shallow clone of `mctlhq/mctl-academy` at
`d9521e19670114307bfd994f00a648d2ddd22397` (merge of #928, `package.json`
version 0.1.170). The issue's pin `4ffd1f44…` (0.1.167) is not present in this
shallow clone. Every file below was read at d9521e19.

### Web recommendation to review path

- `client/src/dashboard/StudyPlanSection.vue` (template, `plan-actions`): for a
  `work` step with `step.next === 'review_mistakes'` it renders
  `<RouterLink to="/mistakes">`. The sibling "Practise this domain" link uses
  `{ path: '/practice', query: { domain: step.domainId } }`. The section
  header says the plan "covers only attempts saved to your account, so it can
  differ from the numbers above, which come from this device".
- `client/src/views/MistakesView.vue`: `mistakesBundle = questionsForCourse(currentCourseId)`
  (no domain filter); `sessionKey = practiceStorageKey(userId ?? null, course, "mistakes")`
  (domain defaults to `""`); renders `PracticeContent mode="mistakes"`.
- `client/src/practice/usePracticeSession.ts`:
  - `practiceStorageKey(owner, course, mode, domain = "")` returns
    `"academy.practice.v1." + JSON.stringify([owner, course, mode, domain])`.
  - `eligibleQuestions()` for `mistakes` keeps bundle questions whose latest
    device attempt (`latestPerQuestion(getStoredAttempts())`) has `correct === false`.
  - `makeEntries()` puts unseen questions first, then seen ones, each shuffled with `random`. In mistakes
    mode every eligible question is "seen", so the queue is one shuffle over all
    of the course's domains.
  - `restore()` validates the saved cursor shape and the `progressEpoch`. `reconcile()` refreshes only the
    future part of the queue.
- `client/src/views/PracticeView.vue`: `domain` = `route.query.domain` if it is a string, otherwise `""`.
  The bundle is filtered by `q.domain === domain`, `domainLabel` comes from `domainTitlesFor`, and the session
  key includes the domain. It does not validate the domain: a repeated `domain` widens to the whole course, and
  an unknown one gives an empty bundle. That is out of scope here but is the reason Mistakes must not copy the
  parsing verbatim.
- `client/src/practice/PracticeContent.vue`: props `bundle`, `mode`, `title`,
  `emptyMessage`, `domainLabel`. The "Clear filter" link is hardcoded to `/practice` or
  `/practice?mode=all`. The mistakes-empty section links "Go to practice" to `/practice`. The summary says
  "No mistakes left in this course."
- `client/src/practice/useServerPracticeSession.ts`: `PagePractice.filter` is
  `"remaining" | "all"`. Server sessions do not cover mistakes, so `/mistakes` is always the device-local
  queue.
- `client/src/router/index.ts` `beforeEach`: if `query.course` is a non-empty string it calls `setCourse` when
  `canSelect` (that is, `isCourseAvailable`) is true, then always redirects with `course` removed (`replace`).
  An unselectable course is silently dropped and the remembered course stays.
- `client/src/services/courseCatalog.ts`: `findCourse`, `domainTitlesFor`
  (reads `mock.domains`). `content/courses/*.yaml` reuse ids (`domain-1` exists in
  `agentic-ai-builder`, `agentic-web-search`, `ai-cloudops-engineer`, ...). A domain id is only meaningful
  together with its course.

### MCP recommendation to review path

- `server/academy/dashboard-widget.mjs`: immutable view URIs. `1.0.0`, `1.0.1`,
  `1.0.2` (dashboard), `STUDY_PLAN_APP_URI = 1.1.0`, `STUDY_PLAN_COMPACT_APP_URI = 1.1.1`.
  "every byte change of the view gets a new version here".
- `server/academy/progress-tool.mjs:86`: `dashboardUri = planned ? STUDY_PLAN_COMPACT_APP_URI : DASHBOARD_COMPACT_APP_URI`.
  With the plan on, the tool links 1.1.1. `server/academy/mcp-me.mjs` registers 1.1.0 (kept for cached
  hosts) and 1.1.1.
- `server/academy/dashboard-plan-widget.html` `stepLink()` (around line 463) and
  `server/academy/dashboard-plan-compact-widget.html` (around line 497):
  `review ? "mistakes?course=" + row.id : "practice?course=" + row.id + "&domain=" + s.domainId`.
  The comment says the mistakes page "knows no domain filter". The course-level action
  (`openLink("mistakes?course=" + row.id, "Review mistakes in Academy")`, compact line 564, full line 530) is
  course-wide by design.
- The step objects come from `_meta["ai.mctl.academy/plan"].steps`, which already
  carry `domainId` (`STEP_KEYS` in `tests/academy-mcp-study-plan.test.mjs`). No `_meta` change is needed for
  the link (A9-D1/D3 untouched).
- `tests/academy-mcp-study-plan.test.mjs` `PUBLISHED`: one sha256 per URI. "Changing a view means a new
  version ... never a new digest for an old URI."
- Existing tests: `e2e/study-plan.spec.ts` asserts the review link lands on
  `/\/mistakes$/`. That checks navigation only, not domain fidelity.
  `client/src/__tests__/dashboardPlanWidget.test.ts:487` expects
  `https://academy.mctl.ai/mistakes?course=course-one`.

### Reproduction of the mismatch (static, step 2 of the issue)

Synthetic setup: course C with domains A and B, and device attempts with latest `correct:false` on `a1, a2`
(domain A) and `b1` (domain B). The study plan step for B says `review_mistakes`.
1. Web: `StudyPlanSection` links `/mistakes`. MCP: links `mistakes?course=C`.
2. `MistakesView` bundle = all of C. `eligibleQuestions` = `{a1, a2, b1}`.
3. `makeEntries` returns `shuffle([a1, a2, b1], random)`. The first exercise is from domain A with
   probability 2/3. For example, `random = () => 0` yields `[a2, b1, a1]`: the first exercise is `a2` (domain
   A) although B was recommended.
4. The cursor key `[owner, C, "mistakes", ""]` is shared by every domain recommendation, so a resumed cursor
   from a previous recommendation is reused.

The mismatch therefore remains (no STOP/REUSE). Evidence status: derived from code and NOT EXECUTED. This
run's clone has no `node_modules`, and installing is out of bounds for a read-only investigation. Task 1 turns
this into an executable characterization test before any fix.

### Deployed state checked:

- `$MCTL_GITOPS_ROOT` checkout `/workdir/mctl-gitops` HEAD `ae11766abe0835ce84b6a09085c553feb2838c37`.
  `platform-gitops/services/labs/mctl-academy/values.yaml` (blob `19bb023f37670ec0d868ae0c8fb34f49dd0bdd99`):
  `image.tag "0.1.170"`. Flags `ACADEMY_STUDY_PLAN_WEB: "on"`, `ACADEMY_MCP_STUDY_PLAN: "on"`,
  `ACADEMY_MCP_DASHBOARD: "on"`, `ACADEMY_MCP_APPS: "on"`, `ACADEMY_SESSIONS: "on"`,
  `ACADEMY_MCP_SESSION_WRITE: "on"`, pilot dates 2026-12-11/12. This is newer than the issue's observation
  (gitops `1015106c…`, blob `1566314a…`, 0.1.167). Desired state only.
- `mctl_get_service_status(team=labs, service=mctl-academy)`: ArgoCD `labs-mctl-academy` Healthy/Synced,
  updated 2026-12-14T17:56:39Z, `imageTag 0.1.170`, host `academy.mctl.ai`, port 8080, `hasDatabase true`.
- Not observed (UNKNOWN): the running pod image digest (`mctl_get_service_pods` not called), smoke results,
  #712 approval records, host conformance runs, reference/real-host tests. Nothing here is approval evidence,
  and flags were not touched.

### Rollout reconciliation inventory (#712, read-only)

| Item | Value | Source | Status |
|---|---|---|---|
| Repo main | d9521e19 / 0.1.170 | clone | verified code |
| Issue pin | 4ffd1f44 / 0.1.167 | issue | not in clone (UNKNOWN delta) |
| Desired image | 0.1.170 | gitops values blob 19bb023f | desired only |
| Argo image tag | 0.1.170, Synced/Healthy | mctl_get_service_status | observed controller state |
| Running digest | - | - | UNKNOWN |
| Study plan flags | Web on, MCP on | gitops values | desired only; #712 Dec 6 report says off / per-flag GO; owner to reconcile |
| Smoke / approvals / host conformance | - | - | UNKNOWN |

A separately gated host test plan is needed if real-host verification is missing (task 9).

## Proposed solution

Client-side scope parameter on the existing route, plus one new immutable MCP view version. No server API,
schema, ranking or `_meta` change.

### 1. Scope parsing helper (new, pure)

`client/src/practice/mistakesScope.ts`:

```ts
export type MistakesScope =
  | { kind: "course" }
  | { kind: "domain"; domainId: string }
  | { kind: "invalid"; reason: "repeated" | "malformed" | "unknown_domain" | "course_unavailable" };

const DOMAIN_ID = /^[a-z0-9][a-z0-9-]{0,63}$/;

export function parseMistakesScope(
  query: LocationQuery,                    // route.query
  courseDomainIds: ReadonlySet<string>,    // from findCourse(current).mock.domains
): MistakesScope
```

Rules, in order:
1. `domain` absent: `course`. This is the unchanged ordinary path, even if a stray `course` remained.
2. `course` still present in the query (the guard left it because it was unselectable, see 3):
   `course_unavailable`.
3. `domain` is an array: `repeated`. This applies even if all entries are equal, because a duplicate link is
   not trusted.
4. `domain` is null, empty or fails `DOMAIN_ID`: `malformed`.
5. The id is not in `courseDomainIds`: `unknown_domain`.
6. Otherwise: `domain`.

The domain set comes from the canonical course metadata already shipped in `course-catalog.json` (generated
from `content/courses/*.yaml`), the same source `StudyPlanSection` uses for plan steps. No second catalog is
created.

### 2. Router guard (narrow change)

`client/src/router/index.ts` `beforeEach`: keep today's behavior with one exception. When `to.path ===
"/mistakes"`, `domain` is present and `canSelect(queryCourse)` is false, return `undefined` (no redirect) so
that `course` stays visible to the view. This is idempotent: no loop, because nothing is redirected. All other
paths, and `/mistakes` without `domain`, keep stripping `course` as today. A selectable course is set and
stripped as today, so the domain is validated against the course the link named.

### 3. MistakesView

`client/src/views/MistakesView.vue`:
- `scope = computed(() => parseMistakesScope(route.query, new Set(findCourse(course)?.mock.domains.map(d => d.id) ?? [])))`.
- `domainId = scope.kind === "domain" ? scope.domainId : ""`.
- `sessionKey = practiceStorageKey(owner, course, "mistakes", domainId)`. The key for the course scope is
  byte-identical to today's (`domain` defaults to `""`), so existing saved cursors keep resuming.
- `mistakesBundle = questionsForCourse(course).filter(q => !domainId || q.domain === domainId)`.
- `invalid` renders a small inline section (`data-testid="mistakes-link-invalid"`, `role="status"` heading):
  "This review link does not match a domain of <course title>." or "...is for a course that is not available
  here.". It links "Review all mistakes in this course" (`/mistakes`) and "Open progress" (`/dashboard`).
  It does not mount `PracticeContent`, so no session is created or restored and no `localStorage` write
  happens.
- Otherwise, `PracticeContent :key="sessionKey"` with `domain-label`, a new `domain-id` prop, and a
  domain-aware `empty-message`.

`:key="sessionKey"` already remounts on owner, course or domain change, so no previous-domain cursor, revealed
options or feedback survive the change. This is the same mechanism `PracticeView` uses.

### 4. PracticeContent (additive prop)

`client/src/practice/PracticeContent.vue`: new optional prop `domainId?: string` (default `""`). It only
affects behavior when `mode === "mistakes"`:
- "Clear filter": `/mistakes` in mistakes mode. Practice modes are unchanged.
- mistakes-empty "Go to practice": `/practice?domain=<domainId>` when `domainId` is set, otherwise `/practice`
  as today. Add a ghost "All mistakes in this course" (`/mistakes`) when `domainId` is set.
- Summary: "No mistakes left in this domain." when `domainId` is set, otherwise the existing course text.

Practice callers do not pass `domainId`, so their rendering is byte-identical (snapshot tests confirm this).

Empty message for the domain scope (MistakesView): "No open mistakes in this domain from this device's
progress. The study plan counts attempts saved to your account, which can differ from this device." This
states the intentional divergence. It adds no storage and does no syncing.

### 5. Web study plan link

`StudyPlanSection.vue`: `to="/mistakes"` becomes `:to="{ path: '/mistakes', query: { domain: step.domainId } }"`.
The aria-label is unchanged.

### 6. MCP view 1.1.2 (new immutable version)

- New `server/academy/dashboard-plan-domain-widget.html` (copy of `dashboard-plan-compact-widget.html`) with
  `stepLink` changed to
  `"mistakes?course=" + row.id + "&domain=" + encodeURIComponent(s.domainId)` for review steps. The practise
  path also gets `encodeURIComponent` (a no-op for current ids). The stale comment is updated. Course-level
  actions are unchanged.
- New `server/academy/dashboard-plan-domain-widget.mjs` with `registerStudyPlanDomainWidget`, mirroring
  `dashboard-plan-compact-widget.mjs` (a module next to the document, as `tests/no-model-call.test.mjs`
  expects).
- `dashboard-widget.mjs`: `export const STUDY_PLAN_DOMAIN_APP_URI = "ui://academy/dashboard/1.1.2"`.
- `progress-tool.mjs`: `planned ? STUDY_PLAN_DOMAIN_APP_URI : DASHBOARD_COMPACT_APP_URI`.
- `mcp-me.mjs`: also register 1.1.2 under the same `ACADEMY_MCP_STUDY_PLAN` gate. 1.1.0 and 1.1.1 stay
  registered byte-identically for cached hosts. Those cached views keep course-wide links, which is a known,
  documented limitation of the immutable-URI contract.
- Same `UI_META` (empty CSP allowlists), the same `SITE` origin, and no new `_meta` keys, tool or payload
  bytes.

### Why this way

It reuses the route, bundle, eligibility rule, cursor key format and remount mechanism that `PracticeView`
already proves, and it keeps the server practice and mock engines untouched. Validation is explicit and never
widens. The MCP side follows the repository's own versioning rule instead of mutating a published digest.

## Alternatives

1. **Server-side mistakes sessions with a domain** (extend `PagePractice.filter` with `mistakes`): this would
   unify Web and server sessions, but it adds a server mode, migration-adjacent session-store changes and new
   A6 scope. It contradicts "do not create a parallel session engine" and "no change to server-owned
   practice". Dropped.
2. **Reuse `/practice?domain=<id>&mode=mistakes`**: the domain plumbing is already there, but it changes
   `PracticeView` mode parsing and the flag-on `ServerPractice` branch (which cannot serve mistakes). It also
   breaks the `/mistakes` route identity used by nav, SEO and e2e. Dropped.
3. **Mutate 1.1.1 in place** (no new URI): the smallest diff, but it violates the pinned-digest contract
   (hosts cache by URI), and the test suite rejects it by design. Dropped.
4. **Silently fall back to course-wide review on a bad domain**: friendlier on the surface, but it is exactly
   the widening the issue forbids. Dropped in favor of an explicit invalid state that offers the course-wide
   review as a choice.

## Platform impact

- **Migrations:** none. No DB schema, server API, env var or flag. The behavior ships with the image and
  follows the existing `ACADEMY_STUDY_PLAN_WEB` / `ACADEMY_MCP_STUDY_PLAN` gates, because the links only
  exist where the plan does. `/mistakes?domain=` itself is ungated client routing. It is harmless when no
  link points to it.
- **Backward compatibility:** the course-scope session key is unchanged. Old MCP views keep their bytes and
  digests. Bookmarked `/mistakes` is unchanged. `?course=` handling is unchanged except for the narrow
  `/mistakes` + `domain` + unselectable case.
- **Resources:** a few hundred bytes of client JS and one more ~30 KB view document read at boot when the plan
  is on. No new service, dependency, inference or paid API. Local compute only: unit, e2e and server tests in
  CI.
- **Privacy/security:** no new data collected or sent. The domain id is canonical course metadata already
  present in `_meta` steps and the client catalog. The CSP allowlists are unchanged. `ui/open-link` targets
  the same origin. No bank or source disclosure to hosts (A9-D3). No runtime eligibility check is added
  (CLAUDE.md gate rule).
- **Risks and mitigations:**
  - Device/account divergence makes a recommended domain look empty. Mitigation: honest empty text plus
    links. It is intentional per the issue.
  - The guard change leaks a stray `course` query. Mitigation: limited to `/mistakes` with `domain`, covered
    by router tests.
  - Hosts that cached 1.1.1 keep course-wide links. Mitigation: documented, and the tool links 1.1.2 from
    the next call.
  - Stale domain cursor keys accumulate in `localStorage`. Same behavior as practice domain keys today, and
    they are bounded by the number of domains.
- **Rollout:** after independent review and owner approval, merge (merge commit) to a release-please patch,
  then `mctl_deploy_service action=deploy` to `labs`. Rollback is the previous tag
  (`mctl_rollback_service`). There is no data to undo.
- **Journey metrics (proposed, fixture-only):** domain/action match rate, target 100% over required
  synthetic cases across Web, MCP 1.1.2 and the URL-only fallback; actions to first useful exercise (baseline
  1 click + random domain, target 1 click + correct domain); stale/empty correctness; fallback success; zero
  unauthorized disclosure or write. No real-user telemetry. Any measurement beyond fixtures goes through #714
  with separate consent and approval.
