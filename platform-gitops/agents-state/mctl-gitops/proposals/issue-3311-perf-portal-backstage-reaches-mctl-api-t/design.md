# Design: issue-3311-perf-portal-backstage-reaches-mctl-api-t

## Current state
- `platform-gitops/bootstrap/templates/mctl-platform/mctl-portal.yaml` (768
  lines at clone HEAD `0053444`; line numbers match the issue's `e69677c28`):
  - `:365` starts the Backstage `appConfig`; `:368` `app.baseUrl` and `:372`
    `backend.baseUrl` are `https://app.mctl.ai`; `:376` CSP `img-src`
    `https://ui.mctl.ai`.
  - `:599` `{{- if (default dict .Values.surfacePortalToken).enabled }}`
    wraps the `workItems` block; `:600-604` comment says this appConfig is
    the only config the pod loads; `:605-608` `workItems.baseUrl:
    https://api.mctl.ai`, `surfaceToken: ${MCTL_SURFACE_PORTAL_TOKEN}`,
    `actionsEnabled: false`; `:609` `{{- end }}`; `:610` `resourceUsage:`
    follows at the same indent.
  - No `customDomains` key anywhere in the file, so custom-domains-backend
    uses its code default `https://api.mctl.ai`.
  - Other public hits from the issue's grep: `:53` `VAULT_ADDR`, `:458,473,487`
    OIDC `metadataUrl`, `:540` `argoWorkflows.baseUrl`, `:563,571` issuers,
    `:582-583` redirect URIs.
- `platform-gitops/bootstrap/values.yaml:476-477`: `surfacePortalToken.enabled: true`.
- `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`:
  NetworkPolicy `allow-mctl-api-ingress` in `mctl-api`, `podSelector: {}`,
  one `ingress` element with no `ports` and peers: same namespace, `traefik`,
  `kube-system`, `monitoring`, `argo-workflows`, `mctl-glovo` server pod
  (namespace AND pod selector), `admins`. Backstage is not admitted directly,
  so today it can only reach mctl-api via Traefik.
- `platform-gitops/bootstrap/templates/mctl-platform/backstage-netpol.yaml`:
  `backstage` has an Ingress-only policy (`policyTypes: [Ingress]`); no
  egress policy, so no egress rule is needed.
- The Service URL `http://mctl-api.mctl-api.svc.cluster.local:8080` is already
  used by `argo-workflows/config/mctl-platform-config.yaml:34` and
  `cwft-global-workflow-completion-hook.yaml:98`.
- `docs/runbooks/in-cluster-service-discovery.md`: `:179` the `api.mctl.ai`
  line (path allowlist, `/metrics` clusterOnly, Host routing, rate limits:
  no blocker); `:217-218` rows M15/M16 "migrate in PR C1"; `:281` C1 = new
  ingress rule for the Backstage pod.
- `.github/workflows/validate-manifests.yml:198-244` lints and templates
  `platform-gitops/bootstrap` with `bootstrap/values.yaml`.
- `platform-gitops/governance/` holds only `agent-credential-delivery.yaml`,
  `control-plane-failure-paths.yaml`, `policy-checkpoint-coverage.yaml`;
  `public-endpoint-dependencies.yaml` (#3305) is not present yet.

Deployed state checked:
- `mctl_list_services(team=backstage)`: argocd ok, complete, 0 items. Backstage
  is a platform Application rendered by root-app (bootstrap chart), not a
  tenant catalogue service, so the deployed config is the bootstrap template
  above.
- Live Backstage pod labels and current custom-domains status codes: not
  observed in this run (no read-only tool exposes the backstage namespace pod
  template). Labels are taken from the issue; see Open questions in
  requirements.md.
- mctl-portal source (`504adbf87`) and mctl-api source (`654514096`): not
  cloned in this run; client and server line references are the issue's and
  the runbook's.

## Proposed solution
1. **work-items transport.** In `mctl-portal.yaml:606` change
   `baseUrl: https://api.mctl.ai` to
   `baseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080`. The block stays
   inside the `surfacePortalToken` conditional (the surface token is what it
   authenticates with). This covers the three `workItems.baseUrl` consumers:
   work-items-backend, tenant-backend creator resolution, and the
   ZITADEL-module customer sign-in resolver.
2. **custom-domains transport.** After the `{{- end }}` at `:609` and before
   `resourceUsage:`, add at the same 12-space indent:
   ```yaml
   # plugins/custom-domains-backend: set explicitly so the code default
   # (https://api.mctl.ai) is never used. No token: customDomains.token is
   # unset today and stays unset.
   customDomains:
     baseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080
   ```
   Being outside the conditional, it renders whether or not
   `surfacePortalToken.enabled` is true. No `token` key is added.
3. **Internal vs public comment.** Next to the two keys, a comment block:
   internal transport (`workItems.baseUrl`, `customDomains.baseUrl`): plain
   server-to-server calls, per runbook in-cluster-service-discovery.md M15/M16
   and the 2026-12-06 owner decision; public (`app.baseUrl`,
   `backend.baseUrl`): they generate browser links and cookies; the auth
   issuers and redirect URIs: they are identifiers compared literally by the
   OIDC provider/clients. Out-of-scope public keys (`VAULT_ADDR`,
   `argoWorkflows.baseUrl`, OIDC `metadataUrl`) named with their row/issue.
4. **NetworkPolicy.** Append a second element to `spec.ingress` of
   `allow-mctl-api-ingress`, with a comment (Backstage backend: work-items,
   tenant-backend, sign-in resolution, custom-domains; #3279 C1; also exposes
   `/metrics`, which is clusterOnly telemetry already reachable from
   `argo-workflows`, `admins`, `monitoring`):
   ```yaml
   - from:
       - namespaceSelector:
           matchLabels:
             kubernetes.io/metadata.name: backstage
         podSelector:
           matchLabels:
             app.kubernetes.io/name: backstage
             app.kubernetes.io/component: backstage
     ports:
       - protocol: TCP
         port: 8080
   ```
   A separate element means the `ports` restriction applies only to this peer
   and leaves the existing all-ports element untouched. Namespace AND pod in
   one peer item avoids admitting other `backstage` pods and hostNetwork pods
   (same reasoning as `backstage-netpol.yaml`, #1818).
5. **Allowlist.** If #3305's `public-endpoint-dependencies.yaml` has landed,
   remove the `workItems.baseUrl` pending-migration entry (and a
   `customDomains` entry if one exists; say which in the PR).
6. **Runbook.** No row status change in this PR beyond what the lead records
   after verification (M15/M16 before/after numbers are post-merge).

Why this way: config-only, reversible by revert, mirrors existing in-cluster
callers of the same Service URL, and keeps the plugins' code defaults out of
the path by setting both keys explicitly and non-empty.

## Alternatives
- **Change the plugins' code defaults in mctl-portal.** Dropped: crosses
  repos, couples a gitops migration to an image release, and the follow-up
  fail-closed work is already planned separately by the lead.
- **Admit the whole `backstage` namespace (namespaceSelector only, no ports)
  like `admins`.** Dropped: broader than needed; would admit any future pod
  and hostNetwork pods in that namespace, and all ports.
- **Put `customDomains` inside the `surfacePortalToken` conditional.**
  Dropped: custom-domains does not use the surface token; disabling the flag
  would silently send it back to the public default.
- **Use the short name `http://mctl-api.mctl-api.svc:8080`** (as
  `mctl-agent.yaml:42`). Dropped: the issue and runbook fix the full
  `.svc.cluster.local` form, which the planned fail-closed check will match.

## Platform impact
- No migration; config takes effect on Backstage pod restart after ArgoCD
  sync (appConfig change rolls the Deployment).
- Backward compatible: on revert, unset `customDomains` falls back to the same
  public default as today.
- Resources: none added; removes a Cloudflare/Traefik round trip per call.
- Risks and mitigations:
  - Pod labels differ from the issue's values -> all four consumers time out,
    including customer sign-in. Mitigation: labels read from the live pod on
    2026-12-06; lead runs T2 and one sign-in right after sync; revert is one
    commit.
  - Plaintext HTTP on the Backstage -> mctl-api hop carries the surface:portal
    token and user-bound calls. Accepted under the 2026-12-06 owner decision;
    the same token already crosses Traefik -> mctl-api in plaintext.
  - `/metrics` newly reachable from the Backstage pod: telemetry only,
    clusterOnly, already reachable from three namespaces; named in the PR.
  - `backstage` has no PSA label (admits any pod spec): noted in the PR; does
    not block this row (owner decision and runbook preconditions).
  - Host header changes to the Service name: mctl-api dispatches by Host only
    for the reserved Connect host; tenant/principal come from the token, and
    rate limits key on the principal (runbook `:179`).
