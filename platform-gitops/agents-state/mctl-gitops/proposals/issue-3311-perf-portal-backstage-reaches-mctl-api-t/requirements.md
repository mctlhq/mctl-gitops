# Backstage reaches mctl-api through its in-cluster Service (#3279 PR C1, rows M15/M16)

## Context
Backstage (namespace `backstage`) calls mctl-api through the public host
`https://api.mctl.ai` from four backend consumers: work-items-backend,
tenant-backend (creator principal resolution), the ZITADEL auth module
(customer sign-in resolution) and custom-domains-backend. Every call leaves
the cluster, crosses Cloudflare and re-enters through Traefik. Issue #3311
(task 7 of #3279, epic mctlhq/.github#462) moves those calls onto the
mctl-api Service `http://mctl-api.mctl-api.svc.cluster.local:8080`, following
`docs/runbooks/in-cluster-service-discovery.md` rows M15 and M16 and the owner
decision of 2026-12-06 that allows plaintext HTTP on that hop.

The change is gitops-only: it sets `workItems.baseUrl`, adds an explicit
`customDomains.baseUrl`, documents which URL keys are internal and which stay
public, and admits the Backstage pod (and only that pod, on TCP 8080) in the
`allow-mctl-api-ingress` NetworkPolicy.

## User stories
- AS a platform operator I WANT Backstage's backend calls to mctl-api to stay
  inside the cluster SO THAT they no longer depend on Cloudflare and Traefik
  and stop counting against the public edge.
- AS a security reviewer I WANT the new network path limited to the Backstage
  pod on TCP 8080 SO THAT no other pod in `backstage` or elsewhere gains access
  to mctl-api.
- AS a future maintainer I WANT a comment that lists which URL keys are
  internal transport and which stay public SO THAT link-generation URLs are not
  mistakenly switched to cluster-local addresses.

## Acceptance criteria (EARS)
- WHEN the bootstrap chart is rendered THE SYSTEM SHALL emit, in the Backstage
  appConfig, `workItems.baseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080`.
- WHEN the bootstrap chart is rendered THE SYSTEM SHALL emit a `customDomains`
  block whose only key is
  `baseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080`.
- WHILE `surfacePortalToken.enabled` is either true or false THE SYSTEM SHALL
  render the `customDomains` block (it sits outside that conditional).
- THE SYSTEM SHALL NOT set `customDomains.token` (it is unset today and stays
  unset).
- WHEN `grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)'` runs over
  `mctl-portal.yaml` THE SYSTEM SHALL return no hit for `workItems.baseUrl` or
  `customDomains.baseUrl`; the remaining hits are only `VAULT_ADDR`,
  `app.baseUrl`, `backend.baseUrl`, CSP `img-src`, OIDC `metadataUrl`s,
  `argoWorkflows.baseUrl`, issuers and redirect URIs.
- THE SYSTEM SHALL carry a comment block in the appConfig naming
  `workItems.baseUrl` and `customDomains.baseUrl` as internal transport and
  `app.baseUrl`, `backend.baseUrl`, the auth issuers and redirect URIs as
  public, with the reason for each.
- WHEN `allow-mctl-api-ingress` is rendered THE SYSTEM SHALL contain a separate
  `ingress` element whose single `from` peer combines
  `namespaceSelector kubernetes.io/metadata.name=backstage` AND
  `podSelector app.kubernetes.io/name=backstage, app.kubernetes.io/component=backstage`,
  with `ports` limited to TCP 8080.
- THE SYSTEM SHALL leave the existing first `ingress` element of
  `allow-mctl-api-ingress` (no ports, all existing peers) unchanged.
- IF `platform-gitops/governance/public-endpoint-dependencies.yaml` (#3305)
  exists on `main` when the PR is opened THEN THE SYSTEM SHALL remove its
  `workItems.baseUrl` pending-migration entry and state whether a
  `customDomains` entry existed.
- WHEN the PR is reverted THE SYSTEM SHALL return `workItems.baseUrl` to
  `https://api.mctl.ai`, remove the `customDomains` block (code default is the
  same public URL) and remove the new NetworkPolicy element.

## Out of scope
- `VAULT_ADDR` (row M13, PR C2).
- `argoWorkflows.baseUrl` (row M17; TLS behind Traefik today).
- OIDC `metadataUrl` fetches from `auth.mctl.ai` (#3282).
- Code changes in mctl-portal (fail-closed on missing key, http only for
  `*.svc.cluster.local`): a follow-up issue filed by the lead.
- An egress NetworkPolicy for `backstage` (the namespace has none) and PSA
  labels on `backstage`.
- Every runtime check (T2, T3, T4 runtime, pages/sign-in, logs, Cloudflare
  before/after, rollback proof): run by the lead after merge.

## Open questions
- `platform-gitops/governance/public-endpoint-dependencies.yaml` is not on
  `main` at the clone's HEAD (`0053444`); #3305 has not landed. The implementer
  must check again when opening the PR and either edit it or state that it is
  absent.
- The Backstage pod labels (`app.kubernetes.io/name: backstage`,
  `app.kubernetes.io/component: backstage`) come from the issue (read from the
  running Deployment on 2026-12-06); this run could not observe the live pod
  template. They match the Backstage Helm chart's default labels, but the lead
  should confirm T2 (the 200 from the Backstage pod) immediately after sync.
- The "no retry on another base URL" citations live in mctl-portal at
  `504adbf87`, which this read-only gitops run did not clone; the implementer
  must cite the lines in the PR.
