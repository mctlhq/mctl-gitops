# mctl-support calls mctl-api through its in-cluster Service (#3279 PR E, row M12)

## Context
mctl-support (tenant `admins`) builds both its REST client and its MCP client
from one base URL, `MCTL_API_URL`, which is set to `https://api.mctl.ai` in
`platform-gitops/services/admins/mctl-support/values.yaml:86`. Every call
therefore leaves the cluster, goes through Cloudflare and Traefik, and comes
back in. Issue #3309 is PR E of the in-cluster service discovery plan
(mctlhq/mctl-gitops#3279, runbook `docs/runbooks/in-cluster-service-discovery.md`,
row M12). It moves this one transport URL to the mctl-api Service. The OAuth
issuer identifier `MCTL_AUTH_ISSUER` stays public.

This is a one-line gitops change with a comment. Plaintext HTTP to the Service
is covered by the owner decision of 2026-12-06 (runbook design section 6). The
existing `allow-mctl-api-ingress` NetworkPolicy already admits the whole
`admins` namespace, so no NetworkPolicy change is needed.

## User stories
- AS a platform operator I WANT mctl-support to reach mctl-api over the
  cluster network SO THAT its calls skip the Cloudflare/Traefik round trip
  and no longer depend on the public edge.
- AS a security reviewer I WANT the issuer to stay the public identifier and
  the transport URL to be set explicitly SO THAT token validation does not
  change and no public fallback is used silently.

## Acceptance criteria (EARS)
- WHEN the base-service chart is rendered with the mctl-support values THE
  SYSTEM SHALL emit container env `MCTL_API_URL=http://mctl-api.mctl-api.svc.cluster.local:8080`.
- WHILE mctl-support runs THE SYSTEM SHALL keep `MCTL_AUTH_ISSUER=https://api.mctl.ai`.
- WHEN the values file is grepped for `https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)`
  THE SYSTEM SHALL return only `SUPPORT_PUBLIC_URL` (own public URL),
  `MCTL_AUTH_ISSUER` (identifier) and the `SUPPORT_AUDIENCE_ENFORCEMENT`
  comment (`https://support.mctl.ai`), plus any new comment line that names
  the issuer. `MCTL_API_URL` SHALL NOT be among them.
- WHILE the value is rendered THE SYSTEM SHALL set `MCTL_API_URL` explicitly
  and non-empty, so the code default `https://api.mctl.ai`
  (mctl-support `src/mctl_support/config.py:310@f16c86589`, used only when the
  variable is absent) never applies.
- WHEN the PR is opened THE SYSTEM SHALL contain no NetworkPolicy diff, and
  the PR body SHALL state that `allow-mctl-api-ingress`
  (`platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml:51-53`)
  admits `admins` and name the known T2 gap (any pod in `admins` is admitted).
- IF `platform-gitops/governance/public-endpoint-dependencies.yaml` (#3305)
  exists on `main` when the PR is prepared THEN THE SYSTEM SHALL remove the
  `MCTL_API_URL` `pending-migration` entry for
  `services/admins/mctl-support/values.yaml` and reclassify the
  `MCTL_AUTH_ISSUER` entry as `oidc-issuer` if it is still `pending-migration`.
- WHEN the PR is opened THE SYSTEM SHALL update runbook row M12 in
  `docs/runbooks/in-cluster-service-discovery.md` to record the migration
  (status only; the before/after Cloudflare counts are added by the lead after
  merge).
- IF the change is reverted THEN THE SYSTEM SHALL render
  `MCTL_API_URL=https://api.mctl.ai` again.

## Out of scope
- Any code change in mctl-support (fail-closed on absent `MCTL_API_URL`,
  http only for `*.svc.cluster.local`): a follow-up issue filed by the lead.
- Narrowing `allow-mctl-api-ingress` to the mctl-support pods: mctl-agent and
  the agents worker depend on the namespace-wide admit.
- TLS to the Service, and changing `MCTL_AUTH_ISSUER`.
- Every other row of #3279 (M1-M11, M13-M22).
- Runtime verification (T2, T3, T4 at runtime, end-to-end, Cloudflare counts,
  rollback proof): run by the lead after merge, never by the implementer.

## Open questions
- The mctl-api Service is rendered by the external chart (mctl-api repo
  `helm/`, pinned at `ddb6f57e`, release name `mctl-api`, namespace
  `mctl-api`); it is not in this repo, and `helm` was not available to this
  investigation. The name `mctl-api.mctl-api.svc.cluster.local:8080` is
  grounded in existing in-repo callers (`argo-workflows/config/mctl-platform-config.yaml:34`,
  `cwft-global-workflow-completion-hook.yaml:98`) and runbook line 179. The
  implementer should still render the pinned chart (`helm template mctl-api
  <mctl-api@ddb6f57e>/helm`) and paste the Service name and port, as the issue
  asks; if that is not possible offline, cite the in-repo callers instead and
  say so in the PR.
- Whether #3305 has landed when the PR is prepared is unknown; at clone
  commit `0053444` the `platform-gitops/governance/public-endpoint-dependencies.yaml`
  file does not exist. The allowlist task is conditional.
