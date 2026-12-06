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

### Owner amendments (2026-12-06, on #3282)

The owner's GO came with amendments, in the issue comment of 2026-12-06T12:07Z. They are binding and are folded into the criteria below:

- **Preserve** the exact public issuer, audience and resource, and the trusted discovery metadata.
- **For internal JWKS, introspection and token fetches:**
  - verify ZITADEL's host and authority, and the TLS peer identity;
  - use secure transport for bearer tokens and client credentials, with no silent plaintext downgrade.
- **Keep validation:** issuer, audience, expiry, signature and key rotation.
  - A wrong issuer must be rejected.
  - Negative tests cover an unavailable JWKS and a key rotation.
- **No** generic DNS override, and no disabling of TLS verification.
- **Inventory** each library's actual capabilities. A client that cannot move is justified explicitly.

Consequences for this proposal:
- **TLS for every caller.** The internal endpoint serves **TLS only**, with a certificate from a dedicated internal CA. Callers verify it by name. This holds for JWKS as well: a substituted key set lets an attacker mint accepted tokens, so JWKS is integrity-critical even though it is public data. ADR 0003 decision 4 already rejects plaintext JWKS for the same reason.
- **No owner gate on transport.** The plaintext question in Open questions is answered: plaintext is not acceptable for any caller. The cluster CNI is flannel with the `vxlan` backend, which does not encrypt node-to-node traffic.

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
- THE internal endpoint SHALL accept TLS only. It SHALL present a certificate for `auth-internal.zitadel.svc.cluster.local`, issued by an internal CA used for nothing else.
  - Every switched caller SHALL verify that certificate's chain and name against that CA.
  - The CA is added to the caller's trust **in addition to** the public roots, never replacing them.
  - No switched caller SHALL set `insecure`, `InsecureSkipVerify`, `tls_skip_verify_insecure` or an equivalent. No caller SHALL reach ZITADEL through a DNS override.
- IF a switched caller is presented with a certificate from another CA, or with a name other than the internal endpoint's, THEN it SHALL refuse the connection and SHALL NOT fall back to the public URL silently.
- WHEN a caller reads discovery through the internal endpoint THE SYSTEM SHALL still require the document's `issuer` to equal `https://auth.mctl.ai`, and the caller SHALL reject a document where it does not.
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
  audience, expiry). A token signed by a different issuer SHALL be rejected,
  and so SHALL a token with a wrong audience, an expired token and a token
  signed by a key that is not in the current key set.
- IF the internal JWKS cannot be fetched THEN a switched validator SHALL reject
  every token whose key it does not already hold, and SHALL NOT accept an
  unverifiable token. Each library's cache lifetime for keys it already holds
  is recorded in the inventory.
- WHEN ZITADEL rotates its signing key THE SYSTEM SHALL let a switched
  validator fetch the new key through the internal endpoint and accept tokens
  signed with it. A token signed with a key that was removed SHALL be rejected.
- WHEN a caller is switched THE SYSTEM SHALL change only its fetch URL
  variable. The issuer variable SHALL stay as it is. The change SHALL be one
  PR containing a rollback note and the before/after regression results.
- IF a caller's library cannot set its fetch URL independently of the issuer,
  or cannot trust an additional CA without replacing the public roots, THEN
  THE SYSTEM SHALL keep that caller on the public URL. The caller SHALL be
  recorded as a justified exception, in the #3284 allowlist as class
  `justified-exception` with `tracked_by` #3282, and in the inventory table in
  `docs/runbooks/zitadel-internal-endpoint.md`.
- Each inventory row SHALL cite its evidence: the library documentation or
  source line for the fetch-URL and CA-trust capabilities it claims.
  "Unknown" is not a final state for a row.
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
- (Answered by the owner amendment.) Caller-to-endpoint traffic is TLS with a
  verified peer, for every path including JWKS. The endpoint-to-ZITADEL leg
  stays on ZITADEL's existing plain :8080 listener inside the cluster. That is
  the same leg Traefik uses for the public route today, so it is not a
  downgrade. Giving ZITADEL its own TLS listener is a separate change and out
  of scope; the runbook records it.
- Existing debt, not changed here: the zitadel-iac Terraform provider already
  calls ZITADEL in-cluster over plain HTTP (`insecure = true` in
  `helm-charts/zitadel-iac/iac/provider.tf`) with its admin key. It should be
  tracked as its own issue against the same amendment.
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
