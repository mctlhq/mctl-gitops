# Antigravity plugin packaging and Marketplace readiness for tg.mctl.ai (spike)

## Context

Issue mctlhq/mctl-telegram#1443 asks for a research spike. Google Antigravity
now has a plugin system, `agy plugin install|validate`, and a curated
Marketplace. The question is how to ship the existing hosted Telegram MCP server
(`https://tg.mctl.ai/mcp`) as an Antigravity plugin without changing the
server's security model. That model covers canonical MCTL OAuth, per-user
identity, read-only-first consent, per-client revocation, the send confirmation
gate and audit. The issue also wants an evidence-based decision between a
GitHub-first install, Marketplace preparation, or HOLD. This is a host-specific
slice of #784 and #770. It consumes MCP Apps evidence from #650 and the host
matrix from mctlhq/.github#376 rather than duplicating them.

The repository already ships an Agent Plugins (agent-plugins.org) package for
Cursor: root `plugin.json` (name `mctl-assistant`, version `0.1.0`), `mcp.json`
and `assets/mctl-assistant.svg` (README "Cursor plugin"). Production gitops
already admits Antigravity for OAuth: implicit host, CIMD host, an
`ALLOWED_ORIGINS` entry, and an `MCP_CLIENT_PROFILES` scope ceiling for
`https://antigravity.google/oauth/client-metadata.json`. No Antigravity sign-in
has been observed (docs/platforms/compatibility.md, #1386). The spike therefore
produces a minimal, validated, source-pinned plugin artifact design, a test
plan and a disposition. It is not a production rollout. This proposal
recommends **GO_GITHUB_FIRST** for packaging preparation only, conditional on validation and a separately approved live test (see design.md, "Disposition").

## User stories

- AS an Antigravity user I WANT to install MCTL Assistant with one `agy plugin install https://github.com/mctlhq/mctl-telegram` command SO THAT I can sign in to my own Telegram account without hand-writing MCP config.
- AS the MCTL owner I WANT a dated, source-pinned record of what Antigravity documents versus what we observed SO THAT a Marketplace application makes only truthful claims.
- AS a security reviewer I WANT the plugin to contain only public metadata and the canonical endpoint SO THAT no token, session or secret can ship in it and no plugin content can widen privileges.
- AS a release owner I WANT the plugin manifest version to be bumped by the existing release-please flow and checked in CI SO THAT installed clients detect updates and the schema cannot drift silently.
- AS a growth owner I WANT Antigravity sign-ins counted under their own bounded funnel label SO THAT install-to-first-read conversion can be measured without message content or tokens.

## Acceptance criteria (EARS)

Artifact
- WHEN the plugin package is built THE SYSTEM SHALL consist of `.antigravity-plugin/plugin.json`, a root `mcp_config.json` declaring one remote server `telegram` with `url` `https://tg.mctl.ai/mcp`, and the existing `assets/mctl-assistant.svg` as logo. The existing root `plugin.json`, `mcp.json` and `README.md` SHALL stay in place, with no new repository.
- THE SYSTEM SHALL keep the Antigravity manifest's `name` lowercase kebab-case and SHALL set `displayName`, `description`, `version`, `logo`, `author`, and at most 3 `suggestedPrompts`, all of which are read-only requests.
- IF any plugin file contains a bearer token, an OAuth client secret, a `headers` block, a `variables` credential, a Telegram session string, a phone number or a non-canonical endpoint THEN the packaging CI check SHALL fail.
- WHERE an optional skill is shipped THE SYSTEM SHALL keep it in `skills/telegram-readonly/SKILL.md`, describe only read tools, and set `disable-model-invocation: true`. The skill SHALL NOT reference `send_message`, `prepare_send_message`, `set_send_consent` or admin tools.
- WHILE the plugin is installed THE SYSTEM SHALL authorize every tool call server-side through the existing OAuth scopes, `MCP_CLIENT_PROFILES` ceiling, consent and send gate. No plugin file SHALL be read by the server for authorization.

Validation and release
- WHEN a pull request changes any plugin file THE SYSTEM SHALL run Go packaging tests. WHEN a pinned, checksum-verified `agy` is available THE SYSTEM SHALL validate the repository root with `agy plugin validate --json .`, fail on validator nonzero exit, malformed/missing output, every error and all warnings except explicitly documented shadowed other-tool files (`mcp.json`, `.mcp.json`, `AGENTS.md`, and shadowed root `plugin.json` only if the selected manifest is `.antigravity-plugin/plugin.json`). Strict validation SHALL remain mandatory on a clean standalone staged bundle. IF the CLI is unavailable THEN report SKIPPED, never PASS; no release-ready claim without a recorded pinned validator run.
- WHEN release-please cuts a release THE SYSTEM SHALL bump `.antigravity-plugin/plugin.json` `$.version` to the same `MAJOR.MINOR.PATCH` as the server tag.

OAuth and tools
- WHEN Antigravity connects for the first time THE SYSTEM SHALL use the existing discovery, PKCE and CIMD or DCR path and the existing consent screen with "Read only" preselected. The plugin SHALL NOT pre-register a client or embed a client_id.
- WHILE a connection holds read-only consent THE SYSTEM SHALL refuse `send_message` with the existing permission error.
- WHILE Antigravity CLI ignores `_meta.ui.visibility`, THE SYSTEM SHALL not rely on visibility as authorization. Test the current inventory and deny unauthorized calls to app/model helpers through the actual server, including no-scope and read-only cases. If a future app-only helper is unsafe when visible to the model, exclude it from the compatible surface or HOLD; never widen visibility or grants merely to pass a test.
- IF the host does not advertise `io.modelcontextprotocol/ui` THEN `telegram_dashboard` SHALL still return a plain-text `content` summary alongside `structuredContent`.

Measurement
- WHEN a successfully authorized OAuth grant is associated with an evidence-backed exact Antigravity callback host (`antigravity.google` or the documented `antigravity.google.com` when verified), THE SYSTEM SHALL record only the bounded label `antigravity`. Lookalike/suffix hosts, ambiguous Google redirects and loopback clients remain `other`. No message content, peer, token or IP in metrics.

Evidence and disposition
- WHEN the spike report is written THE SYSTEM SHALL separate "documented (URL, retrieval date)" from "observed (host version, date, redacted evidence)". Every Antigravity cell in docs/platforms/compatibility.md and docs/runbooks/telegram-workspace-validation.md SHALL stay `not tested` / `UNMEASURED` until a separately authorized live run records evidence.
- THE SYSTEM SHALL record exactly one disposition, GO_GITHUB_FIRST. It SHALL list the evidence that would move it to GO_MARKETPLACE_PREPARATION.
- IF the owner has not explicitly approved THEN no Marketplace interest form SHALL be submitted, no live test account SHALL be used, and no production values SHALL change.

## Out of scope

- Submitting the Marketplace interest form or any partner application.
- Live Antigravity testing with a real or disposable Telegram account before a separate GO.
- Any change to `platform-gitops/services/labs/mctl-telegram/values.yaml` (admission is already present).
- A new repository, a second MCP endpoint, a second App bundle, new session stores, admin or hidden tools, auto-enabled write tools.
- The `file` entrypoint (file viewer), the generic MCTL stats and DevLoop listings, and Alice, Glovo and DevLoop plugins.
- Owning the MCP Apps host matrix (#650, mctlhq/.github#376 own it).

## Open questions

- Path resolution: when `.antigravity-plugin/plugin.json` takes precedence, does `agy` resolve `mcp_config.json`, `skills/` and `logo` relative to the repository root or to `.antigravity-plugin/`? The docs say the manifest may live there in multi-provider repos but do not say where the components live. The design assumes repository-root components; task 2 verifies it with `agy plugin validate` before anything merges.
- Does `agy plugin install <github-url>` track a branch, a tag or the default branch, and is there an update command? Update is not documented on 2026-11-29.
- What exact CIMD/DCR client_id, redirect URI and browser Origin do App and CLI use? Google documents `https://antigravity.google.com/oauth/callback` (Build plugins, pre-publish checklist, checked 2026-11-30); existing GitOps admission mentions `antigravity.google` only. Before live validation, prove the exact callback/profile/Origin is admitted without scope widening. If not, HOLD live validation and prepare a separately reviewed, owner-approved narrow admission change; do not modify production here. No static OAuth client secret; a public client ID, if actually required, needs separate contract review.
- Google documents the plugin manifest, complete listing materials, bundled square logo, naming conventions and partner intake; legal publisher eligibility, review decision, privacy and geographic limits still require evidence. No submission or claim of official affiliation.
- Does the Antigravity App negotiate `com.google.antigravity/ui` `aux_pane` or `global` entrypoints without a second resource? Adding an entrypoint removes inline rendering, per the MCP Apps doc. The design keeps inline only until #650 evidence exists.
- The blog posts listed in the issue were not fetched in this run. Pin them in the spike report.
- Production logs were not queried in this run for Antigravity registrations or grants. It is unknown whether any Antigravity user has already connected, so this is a gap and not an observed zero.
- Upstream doc facts were retrieved through a summarizing fetcher on 2026-11-29. In particular, the doc's prose names both `url` and `serverUrl` while its example uses `url`. Re-pin verbatim excerpts in the spike report before relying on them.
