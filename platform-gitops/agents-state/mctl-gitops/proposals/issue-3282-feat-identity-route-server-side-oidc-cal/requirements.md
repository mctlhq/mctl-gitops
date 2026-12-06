# Route server-side OIDC calls to ZITADEL inside the cluster without changing the issuer

## Context

Issue mctlhq/mctl-gitops#3282 is part of the Edge Independence epic (mctlhq/.github#462,
ADR `docs/adr/0005-edge-independence.md`, decision 3). Today every in-cluster
workload that fetches ZITADEL's discovery document or JWKS, or calls its token,
introspection or userinfo endpoint, uses `https://auth.mctl.ai`. That request
goes out through Cloudflare and comes back through the Hetzner LB and Traefik.
When Cloudflare steers Free-plan traffic to a distant data center (#3144), these
calls take seconds and token validation and machine-token refresh slow down
or fail with them.

The owner said GO on 2026-12-06, with conditions. The issuer stays
`https://auth.mctl.ai` everywhere. Only server-side fetch targets move. A
caller moves only if its library separates the fetch URL from the issuer.
ZITADEL must still resolve the correct instance. Browser flows stay public.
Service authentication must not weaken. This proposal adds one internal fetch
endpoint for ZITADEL, inventories every caller with a decision (switch or
justified exception), and switches callers one PR at a time with a regression
suite and a rollback for each.

## User stories

- AS a platform operator I WANT in-cluster JWKS, discovery, token and
  introspection calls to reach ZITADEL without leaving the cluster SO THAT a
  Cloudflare steering episode does not slow or break token validation and
  machine-token refresh.
- AS an MCP client (claude.ai, ChatGPT, other connectors) I WANT the issuer,
  discovery and authorize URLs to remain `https://auth.mctl.ai` SO THAT exact
  issuer matching and my OAuth flow keep working unchanged.
- AS a security reviewer I WANT the internal path to expose only server-side
  OIDC endpoints, to admit only the callers that were switched, and to leave
  token validation in place SO THAT "internal" never replaces authentication.
- AS the owner of a resource server I WANT each switch to be its own PR with a
  rollback note and before/after regression evidence SO THAT I can revert one
  caller without touching the others.

## Acceptance criteria (EARS)

- THE SYSTEM SHALL keep `https://auth.mctl.ai` as the `iss` claim of every
  ZITADEL-issued token, as the `issuer` of every discovery document it serves
  (public or internal path), and as the configured issuer of every validator
  in this repository.
- WHEN an in-cluster caller requests `/.well-known/openid-configuration`
  through the internal endpoint THE SYSTEM SHALL return a document whose
  `issuer`, `authorization_endpoint`, `token_endpoint`, `jwks_uri` and
  `introspection_endpoint` are byte-identical to the public document.
- WHEN a request reaches the internal endpoint THE SYSTEM SHALL forward it to
  the ZITADEL API Service with the instance host `auth.mctl.ai`
  (`x-zitadel-instance-host`, plus whatever public-host signal the probe in
  task 1 proves necessary), so that ZITADEL resolves the MCTL instance.
- IF a request to the internal endpoint targets a path other than discovery,
  JWKS (`/oauth/v2/keys`), token (`/oauth/v2/token`), introspection
  (`/oauth/v2/introspect`) or userinfo (`/oidc/v1/userinfo`) THEN THE SYSTEM
  SHALL refuse it (404) and never forward it to ZITADEL.
- IF a pod whose namespace is not on the internal endpoint's admitted list
  connects to it THEN THE SYSTEM SHALL drop the connection (NetworkPolicy).
- WHILE a caller is switched THE SYSTEM SHALL still validate every token it
  receives (signature against JWKS, `iss` equal to `https://auth.mctl.ai`,
  audience, expiry). A token signed by a different issuer SHALL be rejected.
- WHEN a caller is switched THE SYSTEM SHALL change only its fetch URL
  variable. The issuer variable SHALL stay as it is. The change SHALL be one
  PR containing a rollback note and the before/after regression results.
- IF a caller's library cannot set its fetch URL independently of the issuer
  THEN THE SYSTEM SHALL keep that caller on the public URL. The caller SHALL be
  recorded as a justified exception (allowlist of #3284 when it exists, and
  the inventory table in `docs/runbooks/zitadel-internal-endpoint.md`).
- WHILE browser-facing flows (authorize, Login V2 UI, redirects, OAuth/OIDC
  discovery served to external MCP clients) are in use THE SYSTEM SHALL serve
  them only on the public `https://auth.mctl.ai` route. The internal endpoint
  SHALL NOT serve `/oauth/v2/authorize`, `/ui/`, `/oidc/v1/end_session` or the
  Console.
- WHEN a switched caller has run for 24 hours THE SYSTEM SHALL show no request
  from the cluster's egress addresses to `auth.mctl.ai` for that caller's
  traffic class in the Cloudflare GraphQL query of #3144.

## Out of scope

- Changing the ZITADEL issuer, ExternalDomain, ingress, TLS or the public
  `auth.mctl.ai` route (`platform-gitops/bootstrap/templates/core-infra/zitadel.yaml`).
- Moving browser-facing flows or the OAuth discovery that mctl-api serves to
  MCP clients.
- Rewriting `*.mctl.ai` in CoreDNS, or weakening Traefik origin mTLS. Both
  are rejected by ADR 0005.
- In-cluster calls to other public hostnames (`api`, `tg`, `alice`, ...).
  These are #3279.
- The #3284 CI allowlist mechanism itself. This proposal only adds entries to
  it if it exists by then.
- Application code changes in mctl-api, mctl-glovo, mctl-portal and Grafana.
  They are listed as cross-repo follow-ups. Only the gitops side is built here.
- Outside-in probes (`infra-components/observability/blackbox/*`). They stay
  public by design.

## Open questions

- Does ZITADEL v4.20.5 derive the issuer and endpoint URLs from
  `x-zitadel-instance-host` alone, or does it also need
  `x-zitadel-public-host` (or `Host: auth.mctl.ai` with
  `X-Forwarded-Proto: https`)? The zitadel-iac provider only proves instance
  resolution (`helm-charts/zitadel-iac/iac/provider.tf`). The read-only probe
  (task 1) decides this before anything is deployed. The proxy config takes
  whichever header set gives a byte-identical discovery document.
- The internal hop is plain HTTP inside the pod network. That is harmless for
  JWKS and discovery, which are public data. Token and introspection requests
  carry client credentials and tokens. Is in-cluster plaintext acceptable, or
  must the cluster CNI be confirmed to encrypt node-to-node traffic first?
  This proposal moves only public-data fetches (JWKS, discovery) until the
  owner answers. Token and introspection switches are gated on this answer.
- The exact ZITADEL chart Service name and port (`zitadel`:8080 is assumed
  from `zitadel-iac/iac/provider.tf` and the `allow-zitadel-http`
  NetworkPolicy). The first PR must confirm it from the rendered chart.
- Source-repo defaults: services whose values set nothing may still call
  auth.mctl.ai from code defaults (mctl-api's ZITADEL upstream,
  mctl-telegram, mctl-alice). They cannot be seen from this repository. The
  inventory (task 3) must include a code search in those repos and the
  Cloudflare query filtered to the cluster egress.
- Grafana's monitoring namespace already reaches ZITADEL pods on :8080
  directly (for the metrics scrape). Should Grafana use the proxy like every
  other caller, or the existing direct path? The proposal uses the proxy, so
  there is a single internal endpoint and a single path allowlist.
