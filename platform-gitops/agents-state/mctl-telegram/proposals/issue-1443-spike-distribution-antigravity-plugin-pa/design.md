# Design: issue-1443-spike-distribution-antigravity-plugin-pa

## Current state

Repository (clone at `feca0ef`, release 0.152.0, CHANGELOG 2026-11-28):

- `plugin.json` (root): Agent Plugins schema `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, `name: mctl-assistant`, `version: 0.1.0`, author `MCTL <support@mctl.ai>`, homepage `https://tg.mctl.ai/`, Apache-2.0. It has no `displayName`, `logo` or `suggestedPrompts`.
- `mcp.json` (root): one server `mctl-assistant`, `type: streamable-http`, `url: https://tg.mctl.ai/mcp`. It is consumed by the Cursor local plugin flow documented in `README.md` ("Cursor plugin": copy `plugin.json` and `mcp.json` to `~/.cursor/plugins/local/mctl-assistant/`).
- `assets/mctl-assistant.svg`: the publisher logo, already referenced from README.
- `release-please-config.json`: `release-type: simple`, one package `.`, no `extra-files`. The plugin `version: 0.1.0` is not bumped by releases today.
- No Go test or workflow references `plugin.json` or `mcp.json` (grep over `*.go`, `.github/workflows/*`). `.github/workflows/agy-review.yml` exists, but it is a PR-review reusable workflow (`mctlhq/.github/.github/workflows/agy-review.yml@main`) and does not validate plugins.
- MCP Apps: `internal/mcp/apps.go` `setWorkspaceToolVisibility` gives every tool `visibility: ["model"]`. It adds `"app"` only for `telegram_dashboard`, `list_dialogs`, `get_messages` and `search_messages`, and puts `resourceUri` (`internal/mcpui/workspace.go` `WorkspaceResourceURI = "ui://mctl-telegram/workspace-3.html"`) only on `telegram_dashboard`. No tool is app-only, so the Antigravity CLI ignoring `_meta.ui.visibility` exposes nothing new to the model. `internal/mcp/workspace.go` returns `NewToolResultStructured(out, summarizeWorkspace(out))`, which is the plain-text fallback the Antigravity MCP Apps doc asks for. Scopes come from `internal/mcp/toolscopes.go` (`telegram_dashboard` requires `telegram:dialogs:read`), and the classes from `internal/mcp/toolclasses.go`. The gates are `MCP_APPS_ENABLED` and `MCP_APPS_WORKSPACE_ONLY`.
- Send path: `prepare_send_message` (apps.go) and the send gate (`evaluateSendGate`) stay server-authoritative. Read-only is the default consent (README "Connecting a client").
- Funnel: `internal/connectfunnel/connectfunnel.go` `ClientLabel` knows only `claude.ai/anthropic.com` and `chatgpt.com/openai.com`. Everything else is `ClientOther`. `internal/oauth/acquisition.go` stores that label on the acquisition snapshot (`internal/acquisition`, which sets no cookie and holds no IP, user agent or referrer). An Antigravity grant is counted today as `other`, so there is no Antigravity baseline.
- Docs: `docs/platforms/compatibility.md` row "Gemini and Google (Gemini custom connectors, Antigravity)" is `not tested` (#1386). `docs/runbooks/telegram-workspace-validation.md` lists "Google Antigravity" P1 as `UNMEASURED` in all three columns. `docs/plans/telegram-workspace.md` step 4 says "#1443 consumes the Antigravity result". `internal/web/platforms.html` says Antigravity is "Admitted, not tested". Tests for these pages exist (`docs/compatibility_test.go`, `internal/web/platforms_test.go`).
- OAuth admission tests: `internal/oauth/server_test.go:1260` covers a DCR with `https://antigravity.google/oauth/callback` under `AllowedImplicitHosts`.

Deployed state checked:
- `mctl_get_service_status(team=labs, service=mctl-telegram)`: Argo CD `labs-mctl-telegram` Synced/Healthy, image tag `0.152.0`, host `tg.mctl.ai`, port 8080, has database.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml` showed:
  - `MCP_APPS_ENABLED: "true"`, `MCP_APPS_WORKSPACE_ONLY: "true"`, `PUBLIC_BASE_URL` and `OAUTH_ISSUER_URL` set to `https://tg.mctl.ai`.
  - `ALLOWED_ORIGINS` includes `https://antigravity.google`.
  - `OAUTH_ALLOWED_IMPLICIT_HOSTS` includes `antigravity.google`. The comment says "the Antigravity CLI registers with a redirect on its own hosted domain".
  - `OAUTH_CIMD_ALLOWED_HOSTS` includes `antigravity.google`, and `OAUTH_CIMD_ACCEPT`/`ADVERTISE` are `"true"`.
  - `MCP_CLIENT_PROFILES` has a record for `client_id: https://antigravity.google/oauth/client-metadata.json` with a five-user-scope ceiling (dialogs:read, messages:read, messages:send, messages:pin, account:manage) and no admin scope.
  - `OAUTH_ACCESS_TOKEN_TTL: "1h"`.
- Not observed: no Antigravity sign-in or tool call in production. Logs were not queried for Antigravity grants in this run, and the absence of evidence is not evidence of absence. This is recorded under Open questions.

Upstream sources (retrieved 2026-11-29 through a summarizing fetcher; the spike report must re-pin verbatim excerpts):
- https://antigravity.google/docs/build-plugins:
  - The manifest is `plugin.json` at the root or at `<root>/.antigravity-plugin/plugin.json`, which "takes precedence". The schema requires only `name` (kebab-case).
  - The Marketplace additionally requires `displayName`, `description`, `version`, `logo` and `author`. `suggestedPrompts` takes at most 3 items.
  - `mcp_config.json` holds `mcpServers.<key>.url` for remote servers, with optional `headers`, `oauth` and `variables`. The runtime name is `<plugin-name>_<server-key>`.
  - Skills live at `skills/<name>/SKILL.md`, with `name` and `description` frontmatter and optional `disable-model-invocation`.
  - Validation supports `--strict` and `--json`. The Build plugins documentation (2026-11-30, sections "Warnings in multi-tool repositories" and "Pre-publish checklist") explicitly permits expected shadowed other-tool files, while strict mode fails warnings. Validate root using structured JSON and an exact documented-warning allowlist; require strict on a clean staged bundle. The same checklist documents `https://antigravity.google.com/oauth/callback`, which is not the host in the inventoried GitOps admission. This is an unverified integration dependency, not a reason to widen OAuth admission.
- https://antigravity.google/docs/plugins?tab=cli (the `/docs/cli/plugins/` URL redirects here):
  - `agy plugin install` takes a Marketplace name, a GitHub URL or a local directory.
  - `agy plugin uninstall|enable|disable <name>` exist. `update` is not documented.
  - An OAuth plugin with no required variables "installs in an enabled state" and prompts for browser sign-in. Marketplace installs need an `agy` sign-in.
- https://antigravity.google/docs/mcp-apps/:
  - App v2.34.0+ renders `ui://` views when `io.modelcontextprotocol/ui` is advertised. The CLI runs tools as plain text and "Ignores `_meta.ui.visibility`".
  - The `com.google.antigravity/ui` entrypoints are `aux_pane`, `global` and `file`. A tool with an entrypoint does not render inline.
  - Limits are 10 MiB HTML and 1 MiB persisted result. CSP is default-deny. The spec is dated 2026-01-26.
- https://antigravity.google/docs/marketplace: the Marketplace is a "curated" catalog of Google and partner plugins, and submission is through an interest form. The page does not document eligibility, review, branding, privacy or geography.
- Not fetched: the two blog posts listed in the issue.

## Proposed solution

This is a spike, so the output is a small artifact plus evidence, not a feature. Everything reuses the canonical endpoint and the server-side gates.

1. Plugin artifact, in-repo, with no new repository.
   - `.antigravity-plugin/plugin.json` takes precedence for Antigravity only, so the Cursor and agent-plugins.org root `plugin.json` stays unchanged:
     ```json
     {
       "name": "mctl-assistant",
       "displayName": "MCTL Assistant (unofficial Telegram connector)",
       "version": "0.152.0",
       "description": "Independent, unofficial, open-source connector to your own Telegram account over OAuth. Read-only by default; sending needs explicit consent and confirmation on tg.mctl.ai.",
       "logo": "assets/mctl-assistant.svg",
       "author": {"name": "MCTL", "email": "support@mctl.ai", "url": "https://tg.mctl.ai/"},
       "homepage": "https://tg.mctl.ai/platforms",
       "repository": "https://github.com/mctlhq/mctl-telegram",
       "license": "Apache-2.0",
       "suggestedPrompts": ["Show my unread Telegram chats", "Summarize today's messages in my work folder", "Open my Telegram dashboard"]
     }
     ```
   - Root `mcp_config.json`: `{"mcpServers": {"telegram": {"url": "https://tg.mctl.ai/mcp"}}}`. It has no `headers`, no `variables` and no static `oauth` client, so discovery, PKCE and CIMD or DCR happen against the server as for every other host. The runtime name becomes `mctl-assistant_telegram`.
   - Optional `skills/telegram-readonly/SKILL.md` with `disable-model-invocation: true`: how to use `list_dialogs`, `get_messages`, `search_messages` and `telegram_dashboard`, plus "sending requires the user to enable it on tg.mctl.ai". A skill is prose. It cannot grant scope, because authority is the token's scopes plus the `MCP_CLIENT_PROFILES` ceiling.
   - Google documents component files at the plugin root even when `.antigravity-plugin/plugin.json` takes precedence. Validate root selection and bundled logo. If the pinned CLI disagrees, stop and record the mismatch or propose a clean staged artifact; do not silently move components to an undocumented location.
2. Version ownership: add `extra-files` to `release-please-config.json` (`{"type":"json","path":".antigravity-plugin/plugin.json","jsonpath":"$.version"}`). The plugin version then equals the server tag (MAJOR.MINOR.PATCH, no `v`), and every release is an update signal. The Cursor root `plugin.json` is left at `0.1.0`, and syncing it is a separate decision.
3. Packaging CI:
   - A new `docs/antigravity_plugin_test.go`, in the existing `docs` package style of `pa_manifest_test.go`, asserts:
     - the manifest is valid JSON and has the Marketplace-required fields;
     - `name` is kebab-case and `suggestedPrompts` has at most 3 items;
     - `logo` exists;
     - `mcp_config.json` has exactly one server whose `url` equals `https://tg.mctl.ai/mcp`, with no `headers` or `variables`;
     - no file under the plugin paths matches token, secret, phone or session patterns;
     - the version equals the latest `CHANGELOG.md` heading;
     - SKILL.md names only read tools.
   - Test the current inventory and actual server-side permission/confirmation refusals for CLI-exposed tools independently of visibility. Do not make future app-only helpers model-visible to pass a test; deny unsafe exposure or HOLD the affected host.
   - Pinned checksum-verified validator: run `agy plugin validate --json .`, capture exit status and JSON independently, reject malformed/missing reports, all errors and warnings other than exactly documented other-tool shadowing/ignored-file cases; include negative fixtures for unexpected warnings and wrong selected manifest. On a minimal staged bundle run `agy plugin validate --strict --json <bundle>`. If unavailable, report SKIPPED, not PASS, and block release-ready claim until a pinned run is recorded.
4. Funnel: recognize only exact successfully authorized and evidence-backed Antigravity callback hosts (`antigravity.google`, and `antigravity.google.com` when verified); Gemini, loopback and lookalike hosts remain `other`. Record 5-minute first successful call and day-7 return using aggregated existing data. Redirect-host attribution is limited and not authentication. Do not alter admission through analytics.
5. Docs: README gets an "Antigravity plugin (GitHub install)" section. It covers `agy plugin install https://github.com/mctlhq/mctl-telegram`, sign-in with "Read only", `agy plugin disable|uninstall mctl-assistant`, and revocation on `https://tg.mctl.ai/telegram/connect/manage`. Each command is labelled "documented, not yet observed" until live evidence exists. `internal/web/platforms.html` gets a short Antigravity subsection. A separate `/platforms/antigravity` page is not created. The compatibility rows stay `not tested`.
6. Spike report `docs/reports/antigravity-plugin-spike.md`:
   - S0 to S7 findings, each split into "documented" and "observed";
   - the OAuth test plan: verify App and CLI client_id, redirect URI (including documented `https://antigravity.google.com/oauth/callback`), discovery, PKCE, browser Origin and profile ceiling against the actual configuration before sign-in. Existing GitOps has `antigravity.google` only; if a different exact callback is needed, prepare a separate narrow, reviewed admission proposal and require owner authorization before any deployment or live test. No wildcard/domain suffix admission or scope expansion. Test first read, refused write, confirmation gates, refresh, revoke, reinstall, manual `{}` launch and text fallback.
   - the disposable test account lifecycle (create, use a synthetic peer, revoke, delete, store redacted evidence only);
   - the Marketplace checklist and draft listing (support `support@mctl.ai`, privacy `https://tg.mctl.ai/privacy`, security `https://tg.mctl.ai/security`, limitations, screenshots only from a recorded run);
   - the owner decisions and the disposition.

Disposition: **GO_GITHUB_FIRST** for isolated packaging preparation. Installability and OAuth admission are not yet proven; any actual GitHub release/live test requires the existing gates and resolution of the exact callback mismatch. Marketplace eligibility and legal publisher requirements remain unverified. Move to GO_MARKETPLACE_PREPARATION only when:
- one recorded App and one recorded CLI run show sign-in, first read, refused send and revoke;
- #650 records the Antigravity inline render, or a graceful text fallback;
- the owner approves the interest form.

Growth hypothesis, recorded as a target rather than a claim:
- At least 60% of Antigravity grants reach a first successful call within 5 minutes. The ChatGPT and Claude labels give the comparison baseline.
- At least 30% of activated accounts make a call on day 7.
- The baseline is recorded for 28 days after the label ships, before any listing.
- Limitations: install count is not observable server-side, and attribution covers the redirect host only.

## Alternatives

- Replace the root `plugin.json` with an Antigravity-shaped one. This was dropped because it would change the Cursor and agent-plugins.org artifact the README documents. `.antigravity-plugin/` exists for exactly this multi-provider case.
- A separate `mctl-antigravity-plugin` repository, or a `mctlhq/.github` plugin monorepo. This was dropped because the issue says "no new repository by default", and a second repository splits version ownership from the release-please flow here. Revisit through mctlhq/mctl-agents only if a reusable packaging requirement is proven.
- Declare `aux_pane` or `global` entrypoints now. This was deferred because a tool with an entrypoint stops rendering inline (MCP Apps doc), and there is no #650 evidence yet. Inline `telegram_dashboard` is the minimal, already-shipped surface. Entrypoints are a follow-up on the same `WorkspaceResourceURI`, with no second bundle.
- Ship a pre-registered OAuth client or static headers in `mcp_config.json`. This was rejected because it creates a shared credential in a public artifact and bypasses per-client revocation.

## Platform impact

- Migrations: none. No database, GitOps or production change under this proposal. The documented callback mismatch is an explicit live-validation gate and any necessary admission amendment is separately authorized.
- Backward compatibility: the root `plugin.json`, `mcp.json` and the Cursor flow are unchanged. The new funnel label adds one value to `mctl_connect_first_call_total`, so dashboards grouping by client gain one series and existing series are unchanged.
- Resources: negligible. The work is static files, one test file, one label branch and an optional CI job.
- Risks and mitigations:
  - Antigravity path resolution differs from documented root layout. Validate with pinned CLI; HOLD or stage a minimal documented bundle, not an unverified fallback.
  - The manifest is bumped by release-please on a non-plugin release. This is acceptable, because update detection is the stated purpose.
  - An unpinned `agy` in CI. Mitigation: the job runs only with a pinned binary and a verified checksum, and otherwise skips and says so.
  - Overclaiming in docs or listings. Mitigation: tests keep the compatibility rows `not tested` unless evidence is linked, and listing copy cites only recorded runs.
  - Trademark or "unofficial" positioning is rejected by Google. This is an owner decision, and the GitHub-first path still stands.
  - The CLI exposes app helpers to the model. Mitigation: a test asserts that no app-only tool exists, and server scopes remain authoritative.
