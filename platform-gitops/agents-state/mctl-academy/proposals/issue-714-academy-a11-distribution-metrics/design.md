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
without date or version and does not separate card from text. A row older than a
chosen age is shown with its date, not silently refreshed.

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
| Cross-host resume | none | count of sessions with answers from both channels (`answered_via`), only after a4-mcp (#746) | before that: a6-hosts (#747) observations only |
| Render | observed matrix rows | `resources/read` count shows fetches, not rendering | host render success is not observable by the server; no view beacon |
| Errors | existing counters, probes, `api_response` lines | error code counts per tool | |
| Server latency | none for successful calls | fixed duration buckets in the same line; p95 against 200 ms | |
| Host latency | manual pilot timing | none | against 1 s, only per observed run |
| Duplicate attempts | none | idempotency replay and conflict counts after A4 | |
| Mandatory model calls | CI check, see below | none | host model usage is not visible to Academy |

Tier B, if approved, is one allowlisted line
`{msg:"academy_mcp_call", endpoint, tool, outcome, ms_bucket}` with
enumerated values, plus a Promtail stage in mctl-gitops. It is new telemetry even
though it holds no identifier: it needs the owner's yes, a privacy review and a
PRIVACY.md sentence. Counts at very low traffic can still describe one person's
activity, so they stay on the private dashboard. Anonymous traffic mixes probes,
smoke runs and scans; the report must say so and cannot separate them without
data this design refuses to log. A missing series is unknown, as the existing
alert rules require.

Zero mandatory model calls: a test asserts that server dependencies contain no
inference SDK and that the practice, mock, progress and MCP paths perform no
outbound request, with CIMD metadata and sign-in providers as the listed
exceptions. In-card navigation without a model turn is a host observation, not a
server property.

## A11c: directory readiness (research only)

Read 2026-12-05 through a page-fetch agent; several pages were only partly
readable. Nothing was registered or submitted.

| Channel | Requirements read | Academy gaps or risks |
| --- | --- | --- |
| Own URL (today) | custom server added by URL; observed in ChatGPT, Claude, Cursor | none; stays the primary path |
| ChatGPT plugin directory (https://developers.openai.com/apps-sdk/app-submission-guidelines , https://developers.openai.com/plugins/deploy/submission) | verified individual or organization; published privacy policy, terms and support URLs; demo account without MFA for authenticated servers; test cases and walkthrough video; only owned or permitted IP, no implied endorsement; explicit annotations; ages 13-17 suitable; domain verification file; one MCP server per plugin | no privacy, terms or support page among site routes (`client/src/router/index.ts`); demo account conflicts with third-party-only sign-in; course titles close to certification names |
| Claude connectors directory (https://claude.com/docs/connectors/building/submission , .../review-criteria , .../authentication , https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy dated 2026-10-27) | submitter on a paid plan; privacy policy, documentation, verified support; test account; three example prompts; tool title and read-only hint; own domains; no IP infringement; screenshots for MCP Apps | privacy and support pages; test account; screenshots; whether an existing paid plan suffices is the owner's to confirm |
| Official MCP Registry (https://modelcontextprotocol.io/registry/about , .../authentication) | preview, breaking changes possible; public remote servers; namespace proof by DNS TXT on the apex or an HTTPS well-known file | DNS change through mctl-gitops or a new static route; exact namespace for a subdomain and cost not verified |
| Cursor directory | the documentation URL redirected to another host and was not followed | NOT VERIFIED |

Not verified in any channel: EU-specific conditions, trademark rules beyond the
quoted headings, review duration, whether anonymous read-only servers need a
test account.

Recommendation: submit nowhere now. Before any listing: the owner decides on the
unsent vendor permission request (`LEGAL.md:87-93`; a listing raises
visibility), publishes privacy and support pages, and rechecks the rules. If one
listing is later approved, start with anonymous `/mcp`: no account, no learner
data.

## Public and personal gates

| Stage | Gate |
| --- | --- |
| Anonymous `/mcp` guide | live; smoke and observed rows |
| Personal `/mcp/me` guide | live with explicit consent; guide states what is read and how to disconnect |
| Practice or mock in hosts | not offered; D1-D3 and a4-mcp, A5, A8 gates |
| Any listing | separate owner approval per channel |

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
- Stop: a metric needs an identifier, a CSP change or a view beacon.

## Rollback

Guide and docs changes revert by PR. A Tier B line has its own flag, default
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
4. A11-D4 Metrics tier: (a) Tier A now, Tier B designed and decided later;
   (b) approve Tier B with A11. Recommend (a).
5. A11-D5 Return rate: (a) not measured; (b) a thresholded aggregate view over
   `user_id` with a migration, grant and privacy review. Recommend (a).
6. A11-D6 `/llms.txt` with public facts: (a) add; (b) skip. Recommend (a).
7. A11-D7 Vendor permission request: (a) decide and, if wanted, send before any
   listing; (b) list under the existing accepted risk. Recommend (a).
