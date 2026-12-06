# Telegram API and AI data-use compliance audit across tg.mctl.ai (research spike)

## Context

Issue mctlhq/mctl-telegram#1630 asks for a product-wide compliance research and
decision package for tg.mctl.ai: how Telegram-derived data flows through the
hosted MTProto server, the Local Bridge daemon, the Personal Assistant (PA),
the communication agent, MCP Apps and external model hosts, measured against
the Telegram API Terms of Service (core.telegram.org/api/terms), the Telegram
content-licensing / AI terms (telegram.org/tos/content-licensing) and the
sponsored-messages rules (core.telegram.org/api/sponsored-messages), plus any
applicable Bot/Mini App terms and data-protection obligations. It is a follow-up
to #852 (disclosures; not duplicated here), #851/#906 (sponsored messages),
and #1621 / PR #1628 (News Feed).

The deliverable is documentation only: a pinned evidence register, a per-scenario
policy matrix with GO / CONDITIONAL / HOLD / NO-GO verdicts, proposed fail-closed
controls, a remediation backlog mapped to existing issues, a draft clarification
request to Telegram (not sent), and a list of potentially urgent findings for
the owner. Preliminary reading of the clone at
`2761b00af5ea3b2d30c99c83fc4c15c7964e6238` already shows candidate urgent findings
(see design.md "Preliminary findings"). For example, sponsored-message views are
reported to Telegram when the ads are returned to the MCP caller, not when they
are shown on screen. The issue says this is not proof of display. Without
owner authorization, the spike changes no flag, code path, deployment or external
correspondence.

## User stories

- AS the product owner I WANT a per-scenario GO / CONDITIONAL / HOLD / NO-GO matrix backed by cited evidence SO THAT I can decide which data uses continue, change or stop.
- AS the product owner I WANT potentially urgent findings listed separately SO THAT I can decide on them without waiting for the full package.
- AS an independent reviewer I WANT every claim tied to a file path, symbol, gitops path or policy clause at a pinned SHA and date SO THAT I can verify the report without trusting its author.
- AS a later implementer I WANT a remediation backlog with testable gates mapped to existing issues SO THAT fixes can be filed and reviewed one at a time.
- AS the News Feed (#1621) work stream I WANT a product-wide policy gate SO THAT feed follow-ups have a clear dependency to satisfy.

## Acceptance criteria (EARS)

- WHEN the report is produced THE SYSTEM SHALL record the repository SHA, the mctl-gitops commit of `platform-gitops/services/labs/{mctl-telegram,mctl-telegram-preview,pa-server,agent-worker-pa}/values.yaml`, and the retrieval date and a quoted clause identifier for each Telegram policy source used.
- WHEN a data flow is listed in the inventory THE SYSTEM SHALL name its code path (file and symbol), its trigger (user call, scheduled job, update listener), its recipients (MCP host, model provider, gateway, logs, database), its retention, and whether its configuration was OBSERVED, DEFAULTED-FROM-CODE or UNKNOWN.
- IF a configuration value can only be set through a Secret (`envFrom` in values.yaml) or runtime state the spike cannot read THEN THE SYSTEM SHALL mark it UNKNOWN and SHALL NOT infer it from code defaults alone.
- WHEN a scenario is evaluated THE SYSTEM SHALL cover every combination of content source (private chat, group, broadcast channel, News Added, For You) and use (ordinary client rendering, metadata only, user-directed inference, summarization, autonomous monitoring, indexing/aggregation, training) and assign exactly one verdict with a rationale.
- WHILE evaluating consent THE SYSTEM SHALL treat account-owner consent, a "no training" setting, and a public post as insufficient on their own for third-party content inference, and SHALL record the gap rather than assume an exception.
- WHEN sponsorship handling is audited THE SYSTEM SHALL compare the hosted path (`internal/mcp/sponsored.go`, `internal/telegram/sponsored.go`, `internal/telegram/sponsored_views.go`) with the Local Bridge path (`cmd/local/daemon.go`) for fetch, cache, label, display, click and view reporting, and for global search (`internal/telegram/search.go`).
- IF a control relies on a model or MCP host behaving correctly (for example, showing sponsored items verbatim) THEN THE SYSTEM SHALL classify it as unverifiable by this service and SHALL NOT count it as evidence of display.
- WHEN a finding could warrant immediate action THE SYSTEM SHALL list it in a separate "Owner decision" section with a proposed fail-closed option and its compatibility impact, and SHALL NOT apply it.
- WHEN the draft request to Telegram is produced THE SYSTEM SHALL name the official contact route and mark the draft "NOT SENT, requires owner authorization".
- WHEN the backlog is produced THE SYSTEM SHALL map each item to an existing issue (#852, #851, #906, #1621, #1152) or mark it "new issue proposed", and SHALL give each item a testable gate.
- WHEN the report is complete THE SYSTEM SHALL state the exact report SHA for independent review and a policy-change review cadence.
- WHILE the spike runs THE SYSTEM SHALL make no runtime change, live RPC, use of real user data, deployment, approval or external correspondence.

## Out of scope

- Any code, flag, configuration or deployment change, including `BROADCAST_CONTENT_ENABLED`, `AGENT_KILL_SWITCH`, `PA_ENABLED` or MCP client profiles.
- Disclosure and copy changes on `/privacy`, `/terms` and the landing page (owned by #852).
- News Feed technical research (owned by #1621 / PR #1628).
- Live ad tests, simulated impressions or any MTProto call.
- Sending the clarification request to Telegram.
- Legal advice: the report separates contractual interpretation from evidence and does not claim legal clearance.

## Open questions

- Deployed value of `BROADCAST_CONTENT_ENABLED`: it is absent from the plain env of `services/labs/mctl-telegram/values.yaml`, and `broadcastContentFromEnv` defaults unset to ON. It could still be set through one of the `envFrom` Secrets, which this run cannot read. Treated as UNKNOWN, most likely ON.
- "News Added" and "For You" do not appear in the code at this SHA. The spike assumes they are the feed surfaces planned in #1621 and evaluates them as proposed rather than deployed.
- Whether the Local Bridge daemon in users' hands runs the same release as the server (0.160.0) is not observable. The spike evaluates the code at the pinned SHA and records version skew as UNKNOWN.
- Which data-protection regime applies (for example GDPR as controller or processor) depends on the operator's establishment and user base. The spike lists the obligations as questions for counsel and does not decide them.
- Should the official contact route for the clarification request be the Telegram API support channel or a legal/DPO address? The spike lists the candidates and leaves the choice to the owner.
