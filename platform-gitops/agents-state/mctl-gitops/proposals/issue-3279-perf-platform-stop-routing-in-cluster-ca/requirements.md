# Stop routing in-cluster calls to our own hostnames through Cloudflare (audit + internal service discovery)

## Context

Issue mctlhq/mctl-gitops#3279 (epic mctlhq/.github#462, MCTL Edge Independence,
P1) follows the root cause found in #3144: during peak hours Cloudflare's
Free-plan Traffic Manager moves our traffic out of FRA to distant data
centers, and every request a pod sends to one of the platform's own public
hostnames (ops, api, tg, tg-preview, secrets, alice, auth) takes the path
pod -> Cloudflare edge -> Hetzner LB -> Traefik -> pod. Over 7 days the
cluster sent roughly 210k such requests (sampled), and they account for most
of the requests that ended up in distant data centers, with origin
handshakes of up to 5.4 s and responses of up to 7 s in those minutes.

The issue asks for two things: an **audit** (map every in-cluster caller of
those hostnames to a workload and decide internal versus public, with a
written reason for each that stays public) and **internal service discovery**
(callers that do not need the public perimeter use the Kubernetes Service
directly, through a base URL that comes from values and is never derived
from the public URL). The `TLSOption default` (client-cert enforcement
against the origin-pull CA) on Traefik, the Cloudflare edge configuration and
origin mTLS stay unchanged. The platform already does this in several places
(mctl-api's `VAULT_ADDR`, `labs/argocd-mcp`'s `ARGOCD_BASE_URL`,
`mctl-platform-config`'s `MCTL_API_URL`, the agent-worker `AGENT_API_BASE_URL`
values); this proposal makes it the rule and finishes the migration.

## Owner amendments and decisions (binding)

The owner's GO came with amendments (issue comment of 2026-12-06T12:07Z):
- caller mapping distinguishes runtime requests from public identifiers and
  link generation, intentional probes and external clients;
- direct Service calls must preserve the authorization enforced at the
  ingress or Cloudflare Access today, including host-based routing, tenant
  isolation and rate limits where they apply;
- credential-bearing traffic is not downgraded without a threat-model
  decision; authenticated, encrypted internal transport is used where needed;
- no silent fallback to the public path when the internal path fails;
- config and code evidence is pinned, and every migrated caller has negative
  authorization tests and a rollback.

Owner decisions of 2026-12-06 (in chat with the lead session, recorded here
and on the issue):
- **mctl-api-bound rows:** plaintext HTTP to the mctl-api Service is accepted
  under the threat model in design §6, provided its preconditions are
  verified (task 1, T5). This covers M5, M7/M8, M12 and M15/M16, and the
  mctl-api code-first rows once their code ships.
- **Every other credential-bearing target** is not covered: Vault (M13,
  M14), Argo CD (M1), mctl-support A2A (M11), and the tg and alice MCP and
  OAuth endpoints (M18-M22). These rows stay blocked until the owner
  accepts a transport for them separately on #3279.
- The amendments are folded into the criteria below and into design §6-§7.

## User stories

- AS a platform owner I WANT in-cluster service-to-service calls to stay
  inside the cluster SO THAT Cloudflare's peak-hour rerouting stops adding
  seconds of latency and failure risk to internal paths.
- AS a service maintainer I WANT a documented convention for internal base
  URLs SO THAT I know which variable is internal, which is public, and which
  public URL I must never change.
- AS a security reviewer I WANT every new in-cluster path to be admitted by a
  narrow NetworkPolicy and to keep the same service authentication SO THAT
  leaving the edge does not widen who can reach a service.
- AS the owner of the CI guard (#3284) I WANT a machine-readable allowlist of
  the public self-calls that remain, each with a reason, SO THAT the guard can
  fail any new unlisted one.

## Acceptance criteria (EARS)

- WHEN the audit is complete THE SYSTEM SHALL have a runbook table with one
  line per identified caller of ops/api/tg/tg-preview/secrets/auth/alice.mctl.ai.
  Each line names the workload, host, user agent (where known), variable(s)
  and class: `runtime-request`, `identifier`, `link-generation`,
  `outside-in-probe` or `external-client`. Only `runtime-request` lines
  migrate. Each line cites config and code evidence as `path:line@sha`.
- THE SYSTEM SHALL NOT add a second machine-readable inventory. Remaining
  public dependencies are entries in #3284's
  `platform-gitops/governance/public-endpoint-dependencies.yaml`, and each
  migration PR removes its `pending-migration` entry there.
- WHEN a `runtime-request` row is migrated THE SYSTEM SHALL list every edge
  control of its target host: Cloudflare Access, zone WAF, rate-limit and
  bot rules, Traefik middlewares, and Host-based routing or tenant
  derivation. For each control it SHALL show that the service enforces it
  too, or that it does not apply. A control that would be lost blocks the row.
- WHEN a migrated call carries a credential over plaintext THE SYSTEM SHALL
  rely on a recorded owner transport decision for that row (§ Owner
  decisions). Rows without one stay `blocked`. No client SHALL disable TLS
  verification.
- IF the internal path fails THEN the caller SHALL fail visibly and SHALL NOT
  retry against the public hostname.
- WHEN a caller is migrated THE SYSTEM SHALL pass negative authorization
  tests on the internal path:
  - no token and an invalid token give 401;
  - another tenant's or principal's token gives 403 where the endpoint is
    scoped;
  - each result is the same as on the public path.
- WHEN a caller is migrated THE SYSTEM SHALL record a tested rollback.
- WHEN a caller's decision is `internal` THE SYSTEM SHALL configure its base
  URL as `http://<svc>.<ns>.svc.cluster.local[:port]` in values (gitops), not
  hard-coded in application code and not computed from the public URL.
- WHEN a caller needs both an identity URL (OAuth issuer, audience, resource,
  redirect URI) and a transport URL THE SYSTEM SHALL keep the identity URL
  public and carry the internal address in a separate `<DEP>_INTERNAL_URL`
  variable.
- WHEN a workload is moved to an internal URL THE SYSTEM SHALL add an ingress
  NetworkPolicy rule on the target namespace that admits that workload only
  (namespaceSelector AND podSelector in one element) and only on the target
  port.
- WHILE a call travels the internal path THE SYSTEM SHALL require the same
  service authentication (bearer token, Vault Kubernetes auth, client auth) as
  on the public path.
- WHILE this proposal is rolled out THE SYSTEM SHALL leave Traefik's
  `TLSOption default`, entrypoints, the Hetzner LB, Cloudflare zone settings
  and the origin-pull mTLS configuration unchanged.
- IF a caller stays public THEN its runbook line SHALL carry the class and a
  reason, and #3284's allowlist SHALL carry the matching entry.
- IF a caller's code cannot take an internal URL through configuration THEN
  THE SYSTEM SHALL record it as blocked, with a `tracked_by` link to the
  source-repo issue, rather than leaving it out. That issue SHALL ask for
  fail-closed behaviour.
- WHEN a migration is rolled out THE SYSTEM SHALL be re-measured with the same
  Cloudflare GraphQL query (`httpRequestsAdaptiveGroups`, zone mctl.ai,
  cluster egress), and the runbook line SHALL record the before and after
  counts. These are the runtime check named in #3284's reconciliation table.

## Out of scope

- OIDC server-side calls to auth.mctl.ai (discovery, JWKS, introspection,
  token endpoint): moved to #3282. They are listed in the inventory with
  `tracked_by: #3282` only.
- The blackbox probes (`infra-components/observability/blackbox/vmprobes.yaml`),
  the access-login probe and the Telegram canary: they test the public path on
  purpose (#3280).
- A new Traefik entrypoint or any change to Traefik/Cloudflare configuration.
  Option 2 of the issue is not used by this proposal.
- The CI guard and its allowlist file (#3284). This proposal supplies the
  rows and removes entries as callers migrate.
- Application code changes in other repositories (mctl-api, mctl-agents,
  mctl-telegram, mctl-portal, mctl-support). This proposal lists them and
  files them as one issue/PR per repository; the code is built there.

## Open questions

- The user agents `tg.mctl.ai node` (~14.6k), `tg.mctl.ai ChatGPT-User /
  Perplexity-User / Claude-User` (~1k each) and `api.mctl.ai claude-code`
  (~3.8k) do not map to any hostname found in gitops values; they come from
  code defaults or runtime configuration. The first implementation task
  identifies them from logs; until then they are inventory entries with
  `workload: unidentified`.
- Whether mctl-api uses `ARGOCD_URL` only as an API base or also to build
  user-facing links. If links, it needs an `ARGOCD_INTERNAL_URL` sibling and
  an mctl-api change instead of repointing `ARGOCD_URL`.
- Whether the MCP servers of mctl-telegram (`/mcp`) and mctl-alice validate
  the request Host or the OAuth `resource` against the URL they are called
  on. If they do, PA's `PA_SERVER_*_MCP_URL` and claude-remote's
  `MCTL_EVENTS_TELEGRAM_MCP_URL` cannot be repointed without code support and
  stay `blocked` until it exists.
- Whether the ~80.5k `ops.mctl.ai Go-http-client/2.0` requests are all
  mctl-api (the argocd NetworkPolicy comment measured ~3.2k calls over 72h
  from mctl-api on 2026-10-12, which is lower than the 7-day count implies).
