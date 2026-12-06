# AI-answer visibility baseline for MCTL (GEO benchmark spike, bounded PoC)

## Context

Issue mctlhq/mctl-web#215 asks whether MCTL appears when developers ask AI
assistants (originally Claude; widened by the 2026-12-03 owner GO_RESEARCH to
ChatGPT, Claude, Gemini, Grok and Perplexity as candidate hosts) which platforms
support MCP or agent deployment, and which site/docs changes would raise that
visibility. The issue owns baseline methodology and evidence only, under parent
roadmap mctlhq/.github#349 (Organic Discovery & Growth). Content recommendations
go to mctlhq/.github#435 (Content Engine), and the aggregate observation schema
goes to mctlhq/.github#434 (agent-native marketing analytics).

mctl-web already has a canonical search-content programme
(`docs/plans/search-content-2026-11.md`) with a Google Search Console baseline,
an `llms.txt` (`public/llms.txt`), and an Organization/WebSite/SoftwareApplication
JSON-LD graph (`nuxt.config.ts`). None of it measures how AI assistants answer.
This investigator run had no authorized access to any consumer chat surface or
search-enabled model API, so no live observation was collected. The baseline
status is **NOT_TESTED**. This proposal defines the frozen panel, rubric, evidence
ledger, scoring tool and manual protocol needed to run the 48-call feasibility
slice once a human approves the budget and the surfaces. It makes no claim about
current visibility.

## User stories

- AS the growth owner (#349) I WANT a dated, auditable baseline of MCTL mention,
  recommendation and citation rates on 2 search-enabled AI surfaces SO THAT
  content work in #435 targets measured gaps instead of guesses.
- AS a reviewer I WANT every observation tied to a frozen prompt ID/version,
  host/mode, timestamp and retained evidence SO THAT a rate can be recomputed and
  challenged.
- AS the #434 analytics owner I WANT a stable aggregate schema SO THAT later runs
  stay comparable without a new runtime.
- AS a platform operator I WANT the experiment to use only existing authorized
  access and a pre-declared budget SO THAT no new account, token, paid API,
  scraping or authority expansion happens.

## Acceptance criteria (EARS)

- WHEN the spike is delivered THE SYSTEM SHALL add a frozen prompt panel
  (`panel-v1`) of 30-50 English non-branded prompts, each with ID, version, intent
  tag, locale, expected canonical MCTL URLs, source provenance and the fixed
  competitor alias set, plus a separate branded positive-control set and
  ambiguous-name negative checks (for example the unrelated MicroPython and
  server-firmware "mctl" CLIs).
- WHEN the panel is frozen THE SYSTEM SHALL mark a 12-prompt feasibility subset
  and record the panel's content hash, so later edits produce a new version and
  never change a scored prompt in place.
- WHEN a prompt references a capability THE SYSTEM SHALL restrict it to shipped,
  verified capabilities (MCP deploy/operate, Telegram MCP, Alice MCP, Academy,
  agent platform) and SHALL tag Agent Connect and Builder prompts as
  `opportunity` so they are scored in a separate stratum.
- WHEN an observation is recorded THE SYSTEM SHALL capture prompt ID/version,
  exact prompt text, UTC timestamp, host, model label as shown, mode
  (`consumer-chat-web` or `api-search`), locale, session freshness and
  personalization limits, retained response evidence (where retention is
  permitted), cited URLs/domains, MCTL mention, competitor mentions, explicit
  recommendation, citation, status (`ok`, `refused`, `error`, `unsupported`,
  `missing`), latency and cost (or `unknown`).
- WHEN rates are computed THE SYSTEM SHALL compute mention, recommendation and
  citation rates as successful valid observations / valid observations per
  provider-mode stratum, and SHALL publish attempted, valid and missing counts
  separately.
- IF an observation is refused, errored, unsupported or missing THEN THE SYSTEM
  SHALL exclude it from the denominator and report it in its own count. It SHALL
  NOT be counted as zero.
- IF a brand alias match is automatic THEN THE SYSTEM SHALL require an
  independent semantic review verdict before the match counts as a mention, so
  ambiguous "mctl" hits that are not MCTL are rejected.
- WHEN results are reported THE SYSTEM SHALL keep consumer-chat and API-search
  results, controls, opportunity prompts and repetitions in separate strata. It
  SHALL report repeat agreement, a 95% Wilson interval per rate, competitor share
  of mentions over the fixed competitor set, and source-domain frequencies.
- IF no authorized surface or approved budget exists at execution time THEN THE
  SYSTEM SHALL record the baseline as `NOT_TESTED` with the blockers and the
  manual protocol. It SHALL NOT substitute web-search snippets, model simulation,
  or the agent's own answer for an observation.
- WHILE the feasibility slice runs THE SYSTEM SHALL stay within at most 48 scored
  calls (12 prompts x 2 surfaces x 2 fresh repetitions) plus at most 4 tagged
  control calls, and within the declared hard budget. It SHALL stop and report
  partial coverage when the budget is reached.
- WHILE the spike is active THE SYSTEM SHALL NOT deploy, publish externally,
  add recurring jobs, add runtime or storage, add analytics or trackers to
  mctl.ai, or change identity, policy or approval boundaries.
- WHEN the slice completes or is declared NOT_TESTED THE SYSTEM SHALL produce a
  findings document with a verdict (REUSE_EXISTING, BOUNDED_POC or DEFER) and
  reasons. It SHALL include a deduplicated, prioritized list of content
  recommendations addressed to #435 and the aggregate schema addressed to #434,
  and SHALL make no promise of visibility uplift.

## Out of scope

- Any change to the production site copy, `public/llms.txt`, `public/sitemap.xml`,
  JSON-LD, or docs.mctl.ai pages. Recommendations are proposed for #435; they are
  not implemented here.
- Running the full 30-50 prompt panel, or Gemini, Grok or Perplexity. Those are a
  proposed next phase with measured cost and a separate GO.
- New provider accounts, tokens, paid API plans, browser automation, scraping,
  or any bypass of provider terms or access restrictions.
- A production service, scheduled job, warehouse, dashboard or MCP App (#434).
- Claims about real user demand, traffic, or causality from a synthetic sample.
- Claude directory submission work (#259) and public docs search (#425). These
  are referenced as duplicates/neighbours only.

## Open questions

- **Authorized surfaces and budget (blocking execution, not the proposal).** This
  run had no access to Claude.ai, ChatGPT, or search-enabled model APIs, and no
  provider credentials were present. A human must name which already-authorized
  surfaces to use: consumer Claude.ai and ChatGPT web search by an operator, the
  Anthropic API web-search tool on existing quota, or both as separate strata.
  The human must also confirm the hard budget proposed in design.md. Until then
  the baseline remains NOT_TESTED.
- Current provider terms for retaining and quoting consumer-chat responses were
  not verified in this run. The protocol defaults to retaining only extracted
  fields plus a short quoted span until someone checks the terms.
- Where the evidence ledger lives: in this repo under `docs/research/` (proposed),
  or in mctlhq/.github next to #349. The proposal uses mctl-web because the
  canonical content plan already lives there.
- Whether "agent deployment" prompts should include Agent Connect and Builder as
  scored prompts. They are proposed as a separate `opportunity` stratum only.
- Exact competitor alias set. A starting set is proposed in design.md and must be
  frozen before any run.
