# Design: issue-714-academy-a11-distribution-metrics

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Nothing here is
built, published or submitted.

## Reuse

| Existing | Reuse |
| --- | --- |
| #683 (closed): homepage, indexable `/mcp-guide`, `/api/mcp-status`, host data in `client/src/seo/mcpGuide.mjs` | extend the guide data; no new landing page |
| Host evidence in `docs/mcp-public-launch.md` and `docs/mcp-personal-dashboard.md` | source of the capability record |
| mctlhq/.github#349 (planning root; Academy no-JS and robots slice released 0.1.96/0.1.97) | its baselines and 28-day windows; no second SEO roadmap |
| Umami page views, disclosed (`client/index.html:56-62`, `PRIVACY.md:20,26`) | guide page visits; no custom events |
| Private usage dashboard over column grants (no `user_id`, deliberately no unique users) | sign-ups, sessions, attempts per day |
| Promtail counters and alerts (`mctl-academy-mcp-alerts.yaml`), blackbox probes | errors, rate limiting, availability |
| `apiErrorLog` logs only status >= 400 (`server/middleware/request-log.mjs:15,55`); runtime lines pass a key allowlist (`runtime-report.mjs:10-29`) | the pattern for any new counter |

## A11a: guides and capability record

One data file lists rows `{client, surface, endpoint, capability, result:
pass|fail|partial|not_run, clientVersion|null, observedAt, serverRelease,
evidenceRef}`. `/mcp-guide` and its no-JavaScript text render from it; a test
compares it with the matrix in the docs. Today's page says "verified" per host
without date or version and does not separate card from text. Staleness age: 90
days after `observedAt` (A11-D8); a row older than that (exactly 90 days is
still current) renders as "observed on <date>, not rechecked" and never as
verified, and nothing refreshes it without a new run. One pure function of row
and current time decides this. The age is evaluated at render time with an
injected clock, in the server's noscript HTML (rendered per request,
`server/spa.mjs`) and in the client view, not at build time; tests cover both
sides of the boundary in both renderers.

Discovery: keep existing canonical, sitemap and noscript rules. Optionally add
`/llms.txt` listing the home, course and guide pages and both endpoint URLs,
generated from the catalog, with the independence disclaimer (A11-D6). Its
effect on any assistant is not verified and no ranking claim is made.

## A11b: metrics

| Metric | Tier A: existing data | Tier B: new aggregate counter | Tier C / not available |
| --- | --- | --- | --- |
| Activation | guide page views; sign-ups per day | successful tool calls per endpoint and tool (no identity) | per-learner funnel; connected-learner count needs a new aggregate grant |
| Completion | attempts per day (backfill caveat) | finished sessions by mode and reason, once A4 tables exist (needs column grant without `user_id`) | completion per learner |
| Return | none | none | needs `user_id` linkage: not measured (A11-D5) |
| Cross-host resume | none | unavailable: see below | a6-hosts (#747) observed runs only |
| Render | observed matrix rows | `resources/read` count shows fetches, not rendering | host render success is not observable by the server; no view beacon |
| Errors | existing counters, probes, `api_response` lines | error code counts per tool | |
| Server latency | mean and request volume for the whole Academy backend from Traefik `traefik_service_request_duration_seconds_sum` / `_count` (buckets are dropped at scrape: `bootstrap/templates/observability/traefik-podscrape.yaml`); all routes and probes mixed, no p95, not MCP-only; unknown if the series is missing (its presence for this service was not queried) | fixed duration buckets per endpoint and tool in the aggregate; p95 against 200 ms is then bucket-bounded | |
| Host latency | manual pilot timing | none | against 1 s, only per observed run |
| Duplicate attempts | none | idempotency replay and conflict counts after A4 | |
| Mandatory model calls | CI check, see below | none | host model usage is not visible to Academy |

Cross-host resume: A4 records `answered_via` as `web` or `mcp`, but under D2
there are no MCP answer writes, so a count of sessions with both channels would
be zero by construction and say nothing. It is reported as unavailable, never 0.
It becomes measurable only in a release where an MCP answer write is registered,
which needs a changed D2, that write built under a4-mcp (#746) and enabled, and
the A4 tables with a column grant; closing a4-mcp alone is not enough. A
web-confirmation path (D2 b) would record `web` and still not show the host
leg; that would need its own recorded field.

Tier B, if approved, is a periodic in-process aggregate: each pod counts calls
in memory by enumerated endpoint, tool, outcome and duration bucket and writes
one `{msg:"academy_mcp_totals", ...fixed numeric keys}` line every 300 s, also
when all are zero, through the allowlisted writer; a mctl-gitops Promtail stage
adds them to counters. Promtail drops an idle metric series after
`max_idle_duration` (the heartbeat block notes this,
`bootstrap/templates/observability/loki.yaml:296`); 5 minutes, the value set at
line 521 and taken here as the default (not rechecked), would equal the
interval, so every totals metric sets `max_idle_duration: 15m`. The stage also
counts the lines (`academy_mcp_totals_lines_total`), the heartbeat carries the
Tier B flag, and a rule gated on that flag compares running pods
(`kube_pod_status_phase`, as `AcademyRuntimeReportMissing` does) with pods
whose line counter increased in the last 15 minutes; a series that merely still
exists does not count. Rule tests: two running pods both reporting is quiet;
one without a line, and one with a stale series, fire. While it fires, totals
for that window are unknown, not low. Duration buckets have a boundary at
exactly 200 ms, inclusive (`ms <= 200` on the unrounded value), tested at 200
and just above; p95 <= 200 ms holds when at least 95 percent of calls are in
buckets up to it. The counter behaviour and the rule expression are not tested
yet. No line per request, so the `request-log.mjs` policy against an access log
of successful requests holds. A pod that stops loses its last partial interval,
so counts are a lower bound, and a pod writing no line is unknown. It is still
new telemetry: owner approval, privacy review and a PRIVACY.md sentence. In a
quiet interval a count of one still places one call within five minutes, so it
stays on the private dashboard.

The rejected alternative is a per-request event log
(`{endpoint, tool, outcome, ms_bucket}` per call). It is an access log in
effect: retention would be whatever Loki applies (to be stated before any
approval; not checked here), and its timestamps can be correlated with ingress,
proxy or sign-in events to single out a person. It is only available as the
separate option A11-D4 (c).

Anonymous traffic mixes probes, smoke runs and scans; the report must say so and
cannot separate them without data this design refuses to log. A missing series
is unknown, as the existing alert rules require.

Zero mandatory model calls, checked on both sides:

- server: no inference SDK among dependencies; practice, mock, progress and MCP
  paths perform no outbound request, with CIMD metadata fetches and sign-in
  providers as the listed exceptions;
- client and views: no inference SDK in `client/package.json` or its lockfile's
  direct dependencies; a static scan of `client/src` and
  `server/academy/*-widget.html` allows only same-origin fetch targets, and the
  views none; the test pins the CSP `connect-src` list
  (`server/middleware/security-headers.mjs:27`, today `'self'` and
  `stats.mctl.ai`), so a browser model endpoint cannot be added unnoticed; the
  views keep empty CSP allowlists and no `ui/message` or
  `ui/update-model-context`.

In-card navigation without a model turn is a host observation, not a property
Academy can test.

## A11c: directory readiness (research only)

Read 2026-12-05 through a page-fetch agent; several pages were only partly
readable. Nothing was registered or submitted. The existing path, adding the
server by URL, needs no listing and stays primary (observed in ChatGPT, Claude
and Cursor). State: met, gap, n/v (not verified), - (not read as a requirement
of that channel; it counts as n/v until recorded as n/a with a reason).

Sources: ChatGPT: https://developers.openai.com/apps-sdk/app-submission-guidelines ,
https://developers.openai.com/plugins/deploy/submission . Claude:
https://claude.com/docs/connectors/building/submission , .../review-criteria ,
.../authentication ,
https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy
(dated 2026-10-27). Linked Terms, not read:
https://support.claude.com/en/articles/13145338-anthropic-software-directory-terms .
Registry: https://modelcontextprotocol.io/registry/about ,
.../authentication .

| Requirement | ChatGPT plugin directory | Claude connectors directory | Official MCP Registry (preview) | Academy evidence or owner action |
| --- | --- | --- | --- | --- |
| Submitter identity | verified individual or organization: n/v for the owner | paid plan: n/v whether the existing one suffices | namespace proof (DNS TXT on the apex or HTTPS well-known file): gap | owner action; DNS goes through mctl-gitops |
| Published privacy policy URL | gap | gap | - | only `PRIVACY.md` in the repository; no site route |
| Terms of service URL | gap | - | - | no terms found in the tree |
| Support contact or page | gap | gap | - | `SECURITY.md` covers vulnerabilities only; GitHub issues otherwise |
| User documentation | n/v | met in part: `/mcp-guide`; troubleshooting gap | - | extend the guide |
| Test account with sample data (authenticated server) | gap (no MFA allowed) | gap | - | sign-in is third-party only; n/a for an anonymous listing, n/v whether still asked |
| Review test cases or example prompts | gap (cases and video) | gap (three prompts; guide has one per host) | - | write them |
| Screenshots | n/v | gap (MCP App screenshots) | - | capture on synthetic data |
| Directory terms and policy acknowledgments | n/v | gap: Anthropic Software Directory Terms and seven required policy acknowledgments plus a confirmation of having run every tool; wording not read | - | owner reads and accepts, or not; nothing accepted |
| No trial or demo submission | n/v, risk: "Plugins should be stable, responsive, and complete. Trial or demo plugins will not be accepted." (guidelines 1.2(b)) | - | - | owner assessment of what is listed |
| Authentication of an authenticated listing | n/v: OAuth with a supported client registration method; Academy not checked against it | n/v as a whole: OAuth 2.0; with CIMD, `client_id_metadata_document_supported: true` and `none` among token endpoint auth methods; callback `https://claude.ai/api/mcp/auth_callback`; S256 PKCE; 401 with `resource_metadata`; discovery, token and refresh time limits | - | in code and tests: CIMD metadata (`tests/oauth-cimd.test.mjs:157`), methods and S256 (`server/academy/mcp-auth.mjs`), challenge (`server/academy/mcp-me.mjs:55-57`); time limits and egress reachability not checked; n/a for an anonymous listing |
| Tool annotations and titles | met: `server/academy/mcp-result.mjs` sets read-only, destructive, open-world explicitly | met: titles and read-only hint | - | recheck on `tools/list` |
| Own domains and APIs | domain verification file: gap | met for `academy.mctl.ai` as far as read | covered by namespace proof | |
| IP, trademark, no implied endorsement | n/v, risk | n/v, risk | n/v | course titles close to certification names; permission request unsent (`LEGAL.md:87-93`) |
| Audience and content rules (ages 13-17) | n/v | n/v | - | owner assessment |
| One MCP server per listing | to choose: anonymous or personal | - | remote public server: met for `/mcp` | |
| Country availability | n/v | n/v | - | |
| Cost | n/v | n/v | n/v | |

Cursor directory: the documentation URL redirected to another host and was not
followed; every requirement n/v. Also not verified: trademark rules beyond the
quoted headings, review duration, the registry namespace for a subdomain.

Recommendation: submit nowhere now. Before any listing: the owner decides on the
unsent vendor permission request (a listing raises visibility), publishes
privacy and support pages, and rechecks the rules. If one listing is later
approved, start with anonymous `/mcp`: no account, no learner data.

## Public and personal gates

A stage is "met" only when each item has a recorded result with date and release;
unrecorded is not met.

| Stage | Verified criteria (what a guide needs to say "verified") |
| --- | --- |
| Anonymous `/mcp` guide | `node scripts/mcp-public-smoke.mjs https://academy.mctl.ai --apps <as deployed> --personal <as deployed>` exits 0; `GET /api/mcp-status` reports `catalog: true`; every running pod writes `academy_runtime` with `mcp_on:1` (rollout check, `docs/mcp-release-runbook.md`); `AcademyMcpUnavailable` (#672 design, section C) not firing |
| Personal `/mcp/me` guide | every pod runs the registry digest; database read-only: `attempts_user_question_latest_idx` valid, migration `1755600000000` applied, no waiting locks; `academy_runtime_*` series for every running pod; `mcp-personal-smoke.mjs --expect on` exits 0; with a synthetic learner `--authed` passes and the 40-minute soak meets its criteria (no failed call or refresh, at least one refresh, p95 <= 1500 ms); revoke gives 401 and deleting the synthetic account leaves zero rows of that account; #672 alerts `AcademyMcpMeChallengeBroken` and `AcademyRuntimeReportMissing` not firing; disclosure text equals `PRIVACY.md` (existing test) |
| Host named as verified | the endpoint's stage met, and a capability row per host, surface and endpoint within the staleness age |
| Practice or mock in hosts | not offered; D1-D3 and a4-mcp, A5, A8 gates |
| Any listing | separate owner approval per channel; every row of its column met, or n/a with a recorded reason; gap, n/v and an unexplained "-" are not met |

Activation gates are different and belong to turning a surface on: the
preflight of `docs/mcp-personal-pilot.md` as written, including the `--expect
off` baseline and zero rows in the OAuth tables, a clean review and green CI,
and a rollback path. Production already has the personal surface on, so the two
baseline items cannot be met again and are not verified criteria.

`/mcp-guide` already publishes Claude and ChatGPT personal connections as
"verified" (`client/src/seo/mcpGuide.mjs`, `MCP_PERSONAL_HOSTS`). Which
verified criteria above were run on production is not established here. Running
the synthetic ones acts on production and needs its own owner GO and task
(task 1a); what happens to the published status is A11-D9.

## Dependencies and GO/NO-GO

A8 is a manifest predecessor and cannot currently be accepted while D2/D3 stand.
A11a and the Tier A report need only A2, A3 and #683. Splitting is a manifest
decision (X1 in `tasks.md`); until merged, the manifest applies. A2's
observation gaps stay gaps: closing #705 does not fill `NOT_RUN` cells.

- GO now: independent review.
- GO later: A11a, Tier A report, readiness record, model-call test, on a fresh
  digest and manifest readiness.
- NO-GO: Tier B without A11-D4 yes; Tier C; any submission or registration;
  paid spend.
- Stop: a metric needs an identifier, a CSP change, a view beacon or a line per
  successful request.

## Rollback

Guide and docs changes revert by PR. The Tier B aggregate has its own flag, default
off; removing the Promtail stage drops the series. Any added static page can be
reverted independently.

## Open owner decisions

1. A11-D1 Directory submissions: (a) none now, revisit later, anonymous first,
   each separately approved; (b) prepare one channel now. Recommend (a).
2. A11-D2 Public pages: (a) privacy and support pages on the site, terms only if
   a chosen directory needs them and the owner approves the text; (b) all three
   now; (c) none until a listing. Recommend (a).
3. A11-D3 Official MCP Registry: (a) defer while preview; (b) register anonymous
   `/mcp` after its own approval. Recommend (a).
4. A11-D4 Metrics tier: (a) Tier A now, Tier B (periodic aggregate) decided
   later; (b) approve the periodic aggregate with A11; (c) a per-request event
   log, with stated retention and the correlation risk above, which departs from
   the `request-log.mjs` policy. Recommend (a); not (c).
5. A11-D5 Return rate: (a) not measured; (b) a thresholded aggregate view over
   `user_id` with a migration, grant and privacy review. Recommend (a).
6. A11-D6 `/llms.txt` with public facts: (a) add; (b) skip. Recommend (a).
7. A11-D7 Vendor permission request: (a) decide and, if wanted, send before any
   listing; (b) list under the existing accepted risk. Recommend (a).
8. A11-D8 Capability row staleness age: (a) 90 days; (b) another age; (c) no
   expiry, date shown only. Recommend (a).
9. A11-D9 Already published personal "verified" statuses: (a) keep them as they
   are until task 1a records the verified criteria, and ship the rule (task 1)
   only with each status either recorded met or shown as unverified; (b) show
   them as unverified now, by its own PR, until recorded; (c) exempt them,
   keeping the observed host run as their only basis. Recommend (a).
