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

- WHEN the audit is complete THE SYSTEM SHALL have a committed inventory
  (`platform-gitops/governance/in-cluster-edge-calls.yaml`) with one entry per
  identified caller of ops/api/tg/tg-preview/secrets/auth/alice.mctl.ai,
  naming the workload, host, user agent (where known), variable(s), decision
  (`internal` or `public`) and, for `public`, a reason.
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
- IF a caller stays public THEN THE SYSTEM SHALL list it in the inventory with
  `decision: public` and a non-empty `reason`, which #3284 uses as its
  allowlist.
- IF a caller's code cannot take an internal URL through configuration THEN
  THE SYSTEM SHALL record it as `decision: internal` with `status: blocked`
  and a `tracked_by` link to the source-repo issue or PR, rather than leaving
  it out.
- WHEN a migration is rolled out THE SYSTEM SHALL be re-measured with the same
  Cloudflare GraphQL query (`httpRequestsAdaptiveGroups`, zone mctl.ai,
  cluster egress IPs), and the inventory entry SHALL record the before and
  after counts.
- WHEN the inventory file changes THE SYSTEM SHALL validate it in CI
  (`validate-manifests.yml`): schema, closed decision/status sets, a reason on
  every public entry, a tracker on every non-done entry.

## Out of scope

- OIDC server-side calls to auth.mctl.ai (discovery, JWKS, introspection,
  token endpoint): moved to #3282. They are listed in the inventory with
  `tracked_by: #3282` only.
- The blackbox probes (`infra-components/observability/blackbox/vmprobes.yaml`),
  the access-login probe and the Telegram canary: they test the public path on
  purpose (#3280).
- A new Traefik entrypoint or any change to Traefik/Cloudflare configuration.
  Option 2 of the issue is not used by this proposal.
- The CI guard itself (#3284); this proposal only produces the allowlist data
  it will consume.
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
