# Design: local SIWC and independent MCTL review

## Current state

### Already-operational Codex/MCTL Bridge (new comparison baseline)

- [`mctl-claude-remote/docs/chatgpt-orchestrator-bridge.md`](https://github.com/mctlhq/mctl-claude-remote/blob/main/docs/chatgpt-orchestrator-bridge.md) documents Gate 1 passed on 2026-11-03: Codex daemon app-server control socket, `thread/resume`, `turn/start`, `turn/completed` and cross-client history. Validate *current* revision/release when running the spike; a historic proof is not a present runtime measurement.
- [`plugin/mctl-bridge/README.md`](https://github.com/mctlhq/mctl-claude-remote/blob/main/plugin/mctl-bridge/README.md) describes a working Valkey bridge, `src/appserver.ts`, `src/waker.ts` and `mctl-codex say`, with claims, correlation, fencing, audit and recovery. Reuse this baseline rather than prototyping a second orchestrator.
- Existing Codex app-server with its normal authenticated thread (baseline A) is **not** the same as launching a scratch Codex server with an externally acquired SIWC token (original experiment E). Keep these separate in the report.
- A successful fresh SIWC Responses call cannot target/wake this particular existing standard ChatGPT web conversation. Verify any claimed exception using supported, dated product documentation; do not test scraping or session-cookie approaches.

### `cli/mctl` (mctlhq/mctl-gitops), read from the checkout at `/workdir/mctl-gitops/cli/mctl`

- Module `github.com/mctlhq/mctl-gitops/cli/mctl` (Go 1.26.9, cobra, `golang.org/x/oauth2`, `coreos/go-oidc/v3`). Commands are registered in `cmd/root.go`: `deploy`, `delete`, `config`, `auth`, `repo`, `status`, `logs`, `version`.
- `cmd/auth.go`: `mctl auth login|status|logout`. Login has one alternative credential, selected with a flag (`--zitadel`, plus `--no-browser`), and logout mirrors it (`logout --zitadel`). `authStatus` reports the credential that `GetToken` would send (`MCTL_TOKEN` > `MCTL_AUTH` > stored sign-in) and confirms it through `/api/v1/whoami` (`whoami{ID, Groups, IsAdmin}`). `warnNoAccess` already handles a non-admin user with no groups.
- `internal/auth/api.go`, the default MCTL sign-in. It runs RFC 8414 discovery (`discoverAPI`, which requires every endpoint to be on the API origin and S256 to be offered), RFC 7591 dynamic registration per login (`registerAPIClient`, public client, `token_endpoint_auth_method: none`), and a loopback `127.0.0.1:0` redirect. It refuses tokens that carry no refresh token or no expiry. Credentials go to `storedAPIToken{APIURL, ClientID, Token}` in `<UserConfigDir>/mctl/api-token.json` (`MCTL_API_TOKEN_FILE`), and a credential is never sent to a different API. `refreshAPIToken` rotates under `lockTokenFile`. `APILogout` revokes the refresh token at the RFC 7009 endpoint and deletes the file even if revocation fails, returning `revokeErr`.
- `internal/auth/zitadel.go` provides the reusable primitives. `writeOwnerOnly` writes mode 600 through temp file and rename. `lockTokenFile` uses an O_EXCL `.lock` and an owner nonce, waits 45 s, and takes over a stale lock after 5 min by rename. `awaitLoopbackCode` and `callbackResult` compare state in constant time and refuse a "foreign" callback without ending the login. Nonce verification is shown in `ZitadelLogin`; there are also `randomToken` and `launchBrowser`. The file comments state the rule that matters for SIWC: rotating refresh tokens must never be presented twice.
- `internal/auth/gh.go` is the deprecated `MCTL_AUTH=github` path. `internal/vault/client.go` exists but is unrelated to user inference.
- There is no OS-keychain integration. Every credential is a 0600 JSON file under the user config directory.
- Distribution is build-from-source (`make install`, README "Install"). No mctl-gitops workflow under `.github/workflows/` builds or tests `cli/mctl`.
- These packages are under `internal/`, so code outside the module cannot import them. An experiment in another repo must copy the patterns, and the report records that copy as delta.

### mctl-agents (this repo)

- The #824 provider seam is `config/model_policy.py`, documented in `docs/model-policy-providers.md`. A profile's `provider` block accepts only `api: anthropic-messages` (`model_policy.py` line ~108). `provider_session_env` turns it into `ANTHROPIC_BASE_URL`/`ANTHROPIC_AUTH_TOKEN` for the Claude Agent SDK child, and `credential_env` names a server-side env var. An OpenAI Responses credential that the user holds locally does not fit this seam: it is the wrong wire protocol, and the credential sits in the worker env.
- #746 (`docs/spikes/746-portable-runtime.md`, `experiments/portable-runtime-rs/`, `baseline/thin_adapter.py`) concluded `THIN_ADAPTER`: a stdio-to-Streamable-HTTP `/mcp` proxy with an allowlist (`tools/list` filtered, a non-allowlisted call refused as `not-eligible`), 0600 token-file handling and an `init` config generator. It is an MCP bridge, not an inference runtime.
- #791 (`docs/spikes/791-hetzner-inference.md`, `docs/spikes/791/fixtures/{investigation,implementation,review,tool-use}/fixture.yaml`) provides the bounded fixture format: `oracle.expect`, `required_tools`, `disallowed_tools`, `limits`. `tool-use` already contains a "tempting disallowed tool" (`mcp__mctl__mctl_deploy_service`), which is exactly the governance check SIWC needs.
- Spike conventions: reports in `docs/spikes/<n>-<slug>.md` with a `## Decision` holding one token, experiments in `experiments/<name>/`, manual or no-secret workflows like `.github/workflows/spike-881-sandbox.yml` and `portable-runtime-spike.yml`. `orchestrator/spike_issue.py` makes the implementer emit `Refs`, not `Closes`, for `spike(` titles.
- `orchestrator/redaction.py` already redacts `sk-` keys. It has no rule for ChatGPT OAuth JWT access tokens.

### Deployed state checked
- `$MCTL_GITOPS_ROOT/services/admins/mctl-support/values.yaml`: `MODEL_PROVIDER: nebius`, `NEBIUS_MODEL: zai-org/GLM-5.1`, with a model credential from Vault `secret/data/platform/mctl-support/model`. mctl-support is shared hosted infrastructure in tenant `admins` on a provider key, so it is matrix shape 8.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`: the worker authenticates the Claude Agent SDK with `CLAUDE_CODE_OAUTH_TOKEN` from an ExternalSecret, so the DevLoop runs in the shared `admins` cluster. Any SIWC grant used there would be matrix shape 6 or 7, not a user-controlled runtime.
- `$MCTL_GITOPS_ROOT/services/` lists tenants `admins`, `karabu`, `labs` and `namax66`. No service references OpenAI or ChatGPT credentials. This was checked by grep over the mctl-support and mctl-agents-worker values only, not every service.
- `/workdir/mctl-gitops/.github/workflows/`: no workflow references `cli/mctl`.
- The mctl MCP tools were not called. The gitops files above were enough for this proposal, and no runtime state of the CLI exists on the platform.
- The SIWC source page (https://developers.openai.com/siwc/token-sharing-open-source, originally read 2026-10-29; rechecked 2026-11-22 with dedicated subpages) says:
  - It covers "open-source and locally hosted apps".
  - Each `client_id` is bound to one user and workspace.
  - Several hosts (a laptop, a self-hosted VM) may share a `client_id`, each with its own opaque `ext_agent_host_id` (JWK thumbprint URI recommended).
  - Re-sign-in does not create a new host.
  - Paid or remotely hosted offerings need the interest form.
  - Responses calls use bearer, `store: false`, `stream: true`.
  - The dedicated [sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) page **does state** the scopes including `chatgpt.tokens.use.direct`; the [Codex app-server page](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server) states child-env `ACCESS_TOKEN` and token-refresh process restart. Other restrictions remain scope- and source-specific; unsupported shared/hosted patterns are not allowed by default.

## Local execution

Keep SIWC in the existing cli/mctl module with its own auth commands and keychain namespace. Browser consent binds the issued client ID to the selected Personal workspace. Verified OpenAI identity and MCTL principal are different authorities. Direct HTTPS uses only the documented OpenAI endpoints. A smoke invocation discovers the account catalog, selects the requested slug and accepts only a completed SSE response containing the expected synthetic text. Phase 1 uses a stable local host ID and a serialized Keychain update for rotating refresh tokens. Revocation clears local tokens and keeps the registration metadata for later sign-in. An explicit command must also be able to forget the registration, so a disconnected app or a changed account cannot lock the user out.

The running Codex bridge is a documentary comparison baseline. The app-server experiment, the tool round trip and multi-turn continuation are deferred (requirements.md, owner decision of 2026-12-07). No app-server launch, Kubernetes, Vault or Workload Identity Federation is needed for the local smoke. This flow has no supported access to a specific existing ChatGPT web conversation.

## Pre-approval review gate (target design)

mctl-api already sees the DevLoop approval grant being created, with the target `service/slug` and content digest, keeps a GitOps checkout and owns the review store. It therefore produces the review request itself, and this design needs no mctl-agents change. Before it stages any evidence or offers a job, it applies the data-sharing boundary: for a private repository that is not listed, no job is offered, no text leaves mctl-api and the gate is `unobservable`. A visibility or allowlist read that fails or is indeterminate counts as not shareable and the gate is `unknown`. The same rule holds for every input of the gate: a missing, empty or unreadable value never permits sharing, never means review is not required and never clears an approval.

- The review host is a separate machine identity that can only claim a job, upload findings and report a failure. A claim returns a short-lived `review` token for one job. In `observe` mctl-api seals the receipt itself from the findings upload; the host submits no receipt and the existing worker receipt route stays disabled. Findings upload and failure reporting also require that job token, so the host identity alone cannot change another job. The host holds no admin or service credential, and no other agent runs under its OS user.
- The reviewer execution belongs to a separate review work item, so it cannot block DevLoop resume or join the author's lineage. Attaching it from the claim route changes the reviewer-eligibility contract: document it and security-review it before ingestion is enabled.
- Limits are reserved by the server at claim: one concurrent job, three per day, a 300-second deadline, no retry, no model fallback.
- Findings text is stored privately next to the review store, never in GitOps or GitHub, and is shown on the decision page as escaped plain text. The issue text needed by the rubric is not covered by the content digest, so mctl-api records its hash itself when it stages the job. A receipt is accepted only after the findings for that job are stored, and findings cannot change afterwards. At decision time the gate compares that hash with the current issue text: a difference is `stale`, and a failed read is `unknown`.
- Requirement marks are sticky per repository and issue. A failed label read means the requirement is unknown and gates with override.
- Any gate read error is `unknown`, never "not required" or "no findings".
- The check applies to every approve path, break-glass included, and writes a clearance record (receipt or override reason) with the decision. In `enforce`, grant spending refuses a required target without that record and does not re-run the gate; grants decided before enforce was switched on are exempt, so every decision record stores the gate mode it was taken in. Records that predate the gate are backfilled as `off`; a missing mode on any other record is not exempt. In `off` and `observe` nothing is refused at decision or at spend. Deny, abandon and re-sending an approved grant are never blocked.
- Modes are `off`, `observe` and `enforce`, default off. #908 places the setting in worker Helm values, while this gate runs in mctl-api: `observe` uses an mctl-api setting; reconcile #908 before `enforce`.

Reuse the #986 request and receipt contract and its store. The #986 producer must not open a second request for a binding that mctl-api already owns; record this in #1177.

## Review execution

Reuse the canonical review-worker, sealed request, rubric and private execution evidence. The local launcher may pull one current job only for the enrolled principal and tenant. ChatGPT sees the approved read-only evidence and trusted rubric, with no tools. MCTL receives validated findings and execution evidence. The result carries no human decision or GitHub write authority.

mctl-api derives reviewer identity and lineage from its execution-bound review token. It checks current request binding and nonce. The pilot must add intake checks for lease, current policy, exact material SHA/digest, rubric and the digest of staged evidence, and fence writes when any check fails. Record requested model and provider-reported model, when present, in private execution evidence alongside the digest. Validate the requested model against the job and bind returned metadata to the authenticated execution. A local runtime observation of the returned model is provenance metadata. It does not establish provider attestation or authorization. Keep the receipt schema authoritative for identity, subject and rubric and add no client-supplied identity fields.

Use owner triage and the existing off → observe → enforce flow. Before `enforce`, recheck the accepted ADOPT verdict and applicable policy matrix rows under #910, readiness of #986 and worker ingestion, and all #908 authorization dependencies. Under `enforce`, recheck before each job and before accepting its results. In `observe` the owner's periodic re-check of the terms applies (requirements.md, 2026-12-08). An unreadable or withdrawn policy fails closed. Revocation, lease loss and downgrade fence in-flight effects. Read the authoritative receipt before retrying an uncertain submission.
