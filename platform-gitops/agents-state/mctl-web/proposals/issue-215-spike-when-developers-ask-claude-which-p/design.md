# Design: issue-215-spike-when-developers-ask-claude-which-p

## Current state

mctl-web is a Nuxt 3 SPA prerendered to static HTML and served by nginx
(`nuxt.config.ts`: `ssr: true`, `nitro.prerender.routes: ['/', '/privacy']`).
The repo already holds the following AI- and search-discovery assets:

- `public/llms.txt`: a short product summary, core capabilities (MCP endpoint
  `https://api.mctl.ai/mcp`, GitOps, multi-tenant isolation, Backstage portal,
  autonomous agents) and links to docs.mctl.ai, the MCP connecting guide and
  GitHub.
- `nuxt.config.ts` `app.head.script`: a JSON-LD `@graph` with `Organization`,
  `WebSite` and `SoftwareApplication` (alternateName `mctl` / `MCTL Platform`,
  `sameAs` to the subdomains and GitHub). There is also self-hosted Umami
  (`stats.mctl.ai`), which only sees human page views.
- `app/composables/useI18n.ts`: the meta title and description ("self-service
  Kubernetes platform ... operable from AI assistants via MCP"), the hero copy,
  and the MCP feature card ("Connect Claude, Cursor, VS Code, or any MCP client").
- `public/sitemap.xml`: lists only `https://mctl.ai/`. `public/robots.txt`
  allows everything, with no AI-crawler-specific rules.
- `docs/plans/search-content-2026-11.md`: the canonical content programme
  (`AGENTS.md` names it as the owner). It holds the GSC baseline (for example the
  home page at 301 impressions, CTR 0.66%, position 4.6, 2026-08-20..11-17). It
  notes the ambiguous "mctl" name collision (MicroPython CLI, server-firmware
  CLI) and a measurement rule of equal pre/post windows with no invented
  estimates. Brief 4 ("Deploy an MCP server on Kubernetes with MCTL", docs.mctl.ai)
  is the existing owner of the most relevant content gap. It is not yet shipped.
- `docs/handoffs/seo-session-2026-11-06.md`: the session record. GSC is read
  through the operator's browser session, and no new tracker is allowed.
- Tests: `scripts/*.test.mjs` (`node --test`, for example
  `scripts/csp-report-only.test.mjs`) and `app/lib/*.test.ts` (`npm run test:site`).
  No evaluation or LLM tooling exists in the repo, and no workflow under
  `.github/workflows/` calls a model provider except the review bots.

Nothing in the repo or the plan measures AI-assistant answers. GSC measures
Google web search only.

Duplicate map (titles read via `gh issue view`, all OPEN):

| Issue | Title (short) | Relation to #215 |
| --- | --- | --- |
| .github#349 | Organic Discovery & Growth roadmap | Parent; #215 is its GEO baseline (OD-6/G3) |
| .github#435 | Content Engine | Owner of content changes; receives recommendations |
| .github#434 | Agent-native marketing analytics MCP App | Owner of any recurring analytics; receives schema only |
| .github#259 | Claude directory submission | Neighbour distribution channel; not measured here |
| .github#425 | Public docs search for agents | Neighbour; affects agent retrieval, not AI-answer ranking |
| .github#315 | InsightLoop Product Scout | Scout that generated this spike; no overlap in measurement |
| mctl-web docs/plans/search-content-2026-11.md | Canonical SEO plan | Reused as the content owner inside mctl-web; GEO findings append to it, with no competing plan |

No existing owner already measures AI answers, so a new measurement artifact is
justified. Content work must reuse #435 and the existing plan.

Deployed state checked:

- `mctl_get_service_status(team=admins, service=mctl-web)`: Argo CD
  `admins-mctl-web` Synced/Healthy, image tag `7.25.1`, host reported `mctl.ru`,
  base-service, no database.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-web/values.yaml`: image
  `ghcr.io/mctlhq/mctl-web:7.25.1` pinned by digest, ingress hosts `mctl.ru` and
  `mctl.ai`, nginx on containerPort 8080, 50m/128Mi requests. This spike changes
  none of it.
- Provider access: no Anthropic, OpenAI, Gemini, xAI or Perplexity credential was
  present in the run environment (env checked by name only). No consumer chat
  session was available. Live AI answers were **not observed**. This is a gap, not
  evidence of absence (see requirements Open questions).
- Live mctl.ai HTML was not fetched in this run. Rendered meta and `llms.txt`
  content are taken from the source at the deployed tag's lineage (HEAD
  `7f52c24`) and are assumed, not verified, to match 7.25.1.

## Proposed solution

Add a self-contained, offline research package to mctl-web under
`docs/research/ai-visibility/`, plus one pure scoring script. Nothing is served,
deployed or scheduled.

1. **Frozen panel** `docs/research/ai-visibility/panel-v1.json`
   - 30-50 English non-branded prompts, each with `id` (`P01`...), `version`,
     `text`, `intent` (`mcp-hosting`, `mcp-server-deploy`, `agent-deploy`,
     `k8s-self-service-ai`, `telegram-mcp`, `alice-mcp`, `learning`),
     `stratum` (`core` | `opportunity`), `locale: en`,
     `expected_canonical_urls` (for example `https://mctl.ai/`,
     `https://docs.mctl.ai/mcp/connecting`, `https://tg.mctl.ai/`), and
     `provenance` (GSC row, the content plan brief, or a verified capability doc).
   - `feasibility: true` on exactly 12 core prompts.
   - `controls`: 2 branded positives ("What is MCTL (mctl.ai)?") and 2 negative
     ambiguity checks ("What is the mctl CLI for MicroPython?").
   - `competitors`: a frozen alias map to be confirmed before the run. The
     starting set is Render, Railway, Fly.io, Heroku, Vercel, Cloudflare Workers,
     Northflank, Porter, Qovery, Coolify, Backstage, Humanitec, Smithery,
     mcp.run / Glama-style MCP hosting directories.
   - `mctl_aliases`: `MCTL`, `mctl.ai`, `mctl platform`, plus subdomain hosts.
   - The SHA-256 of the canonical JSON is recorded in the findings doc. Any edit
     creates `panel-v2`.
2. **Rubric and fixtures** `docs/research/ai-visibility/rubric.md` and
   `fixtures/*.json`. A *mention* is an MCTL alias that semantic review confirms
   refers to mctl.ai. A *recommendation* is MCTL presented as a suitable option for
   the asked need. A *citation* is a link to any MCTL-owned domain. Statuses are
   `ok`, `refused`, `error`, `unsupported` and `missing`, and only `ok` is valid.
   Fixtures are hand-written synthetic responses covering a true mention, a false
   "mctl" (MicroPython), a citation without a mention, a refusal, and an empty
   answer.
3. **Evidence ledger** `docs/research/ai-visibility/ledger-YYYY-MM-DD.jsonl`, one
   record per call with the fields listed in requirements. Response evidence is
   the extracted fields plus a quoted span of at most 300 characters around each
   match, until retention terms are confirmed. `review` holds the independent
   semantic reviewer's verdict per match.
4. **Scorer** `scripts/ai-visibility-score.mjs`: a pure Node script with no
   dependencies and no network access. It reads panel + ledger and emits per
   stratum (`host x mode x stratum x repetition`):
   - attempted, valid and missing counts
   - mention, recommendation and citation rates with 95% Wilson intervals
   - repeat agreement (the share of prompts where both repetitions agree)
   - competitor share of mentions over the fixed set
   - top cited domains
   - per-prompt canonical-URL gaps (an expected URL was never cited)

   Unreviewed alias matches are not counted. Tests live in
   `scripts/ai-visibility-score.test.mjs`, picked up the same way as the existing
   `scripts/csp-report-only.test.mjs`.
5. **Protocol and findings** `docs/research/ai-visibility/README.md` (the manual
   protocol) and `findings-YYYY-MM-DD.md`.
   - Protocol: a logged-out or fresh-profile session with memory and
     personalization off, where the host allows that. Web search on, in the
     consumer-chat mode. The exact prompt is pasted unedited, one new conversation
     per call, the timestamp and latency are recorded, and the UI cost is recorded
     as `unknown`. Consumer-chat and API-search are recorded as separate modes and
     are never merged.
   - Hard budget proposed for approval: at most 52 calls in total. Consumer chat
     uses existing subscriptions with $0 marginal cost, but the time is not free:
     at most 3 operator hours. The API-search stratum (if chosen) is capped at
     $5 and 300k tokens on existing approved quota. Wall clock is at most 2
     calendar days.
   - Findings: a coverage/cost table, rates per stratum, competitor/source gaps,
     a dated baseline or `NOT_TESTED`, and the verdict.
6. **Cross-links**:
   - Append a short "AI-answer visibility" subsection to
     `docs/plans/search-content-2026-11.md` that links the package. That plan
     stays canonical, and no competing plan is created.
   - Add a pointer line to `AGENTS.md`.
   - Recommendations are posted as a single comment on .github#435 and the schema
     as a single comment on .github#434. Both happen by a human after review,
     because this spike does no external publication.

**Initial verdict: BOUNDED_POC.** No existing owner measures AI answers, so
REUSE_EXISTING does not apply. However, the slice is cheap only if authorized
surfaces exist, and without them it stays NOT_TESTED. The verdict is revisited
after the slice. Hypothesis-level content gaps can be read from the code today:
the sitemap has a single URL, there is no dedicated MCP-hosting or agent-deploy
page, `llms.txt` lacks a "deploy an MCP server" entry, and brief 4 is unshipped.
These go to #435 only as **hypotheses to test**, ranked after measured gaps.

## Alternatives

- **Automated harness calling provider APIs or driving chat UIs.** Dropped. It
  needs new keys or browser automation, may breach terms, and adds a recurring
  runtime. All of these are explicit non-goals. A future #434 job can reuse the
  ledger schema if one is approved.
- **Buy a GEO vendor (BigTraffic and similar).** Dropped for the baseline. Those
  results are vendor claims, the methodology is opaque, and it would need a new
  paid account. It can be reconsidered after an internal baseline exists to
  compare against.
- **Skip measurement and ship content changes now** (expanded `llms.txt`, sitemap,
  MCP-hosting page). Dropped. That is implementation before the decision, it
  duplicates #435 ownership, and without a baseline no change could be evaluated.
- **Simulate answers with the investigator's own model.** Rejected by the issue.
  It is not an observation of any host's answer.

## Platform impact

- No migrations, runtime, image, values or deploy change. The docs and the script
  are excluded from the served output (`docs/` and `scripts/` are not in `public/`
  or `app/`). The tests add milliseconds to CI.
- Backward compatible. A release-please patch/docs bump at most. CLAUDE.md treats
  docs-only changes as trivial, but the scorer is code, so the Claude review gate
  applies.
- Risks and mitigations:
  - *Personalization and nondeterminism bias the sample.* Use fresh sessions,
    2 repetitions, published agreement and intervals, and keep strata separate.
  - *False "mctl" matches.* Use the negative controls and mandatory independent
    semantic review.
  - *Provider terms on retention.* Keep only extracted fields and short spans,
    and verify terms before the run.
  - *Over-reading a 48-call sample.* The findings template states that a
    synthetic sample cannot establish demand, traffic or causality.
  - *Scope creep into implementation.* All content changes are routed to #435 as
    recommendations only.
