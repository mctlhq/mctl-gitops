# Tasks: issue-3311-perf-portal-backstage-reaches-mctl-api-t

- [ ] 1. Point `workItems.baseUrl` in
  `platform-gitops/bootstrap/templates/mctl-platform/mctl-portal.yaml` (`:606`)
  at `http://mctl-api.mctl-api.svc.cluster.local:8080`, keeping the block
  inside the `surfacePortalToken` conditional — DoD: diff touches only that
  value; `surfaceToken` and `actionsEnabled` unchanged.
- [ ] 2. Add a `customDomains` block with only
  `baseUrl: http://mctl-api.mctl-api.svc.cluster.local:8080` after the
  conditional's `{{- end }}` and before `resourceUsage:` (depends on 1) — DoD:
  no `token` key; block renders with `surfacePortalToken.enabled` true and
  false; PR text states `customDomains.token` stays unset.
- [ ] 3. Add the internal-vs-public comment block next to these keys (depends
  on 2) — DoD: names `workItems.baseUrl`/`customDomains.baseUrl` as internal,
  `app.baseUrl`/`backend.baseUrl`/issuers/redirect URIs as public with
  reasons, and the out-of-scope keys with M13/M17/#3282.
- [ ] 4. Append a separate `ingress` element to `allow-mctl-api-ingress` in
  `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`
  admitting namespace `backstage` AND pod labels
  `app.kubernetes.io/name: backstage`, `app.kubernetes.io/component: backstage`
  on TCP 8080 only, with a comment that also names `/metrics` — DoD: existing
  element unchanged; diff and rendered form pasted in the PR.
- [ ] 5. If `platform-gitops/governance/public-endpoint-dependencies.yaml`
  (#3305) is on `main`, remove the `workItems.baseUrl` pending-migration entry
  and any `customDomains` entry — DoD: #3284 check green, or the PR states the
  file is absent and nothing was removed.
- [ ] 6. Write the PR body (depends on 1-5) — DoD: cites mctl-portal
  `504adbf87` lines (work-items `plugin.ts:24` `||`, custom-domains
  `plugin.ts:21,56,59` `??`/throw, tenant-backend `plugin.ts:137`,
  `zitadelAuthModule.ts:496`) showing no client retries on another base URL;
  names `plugins/work-items-backend/src/plugin.test.ts` (`readWorkItemsConfig`)
  and the absence of a custom-domains default test; states the T4 property,
  the plaintext-transport decision, the `/metrics` exposure, the missing PSA
  label on `backstage`, that `backstage` has no egress policy, and lists the
  lead's post-merge checks (items 0-8 of the issue).

## Tests
- [ ] T1. Render: `helm template test platform-gitops/bootstrap -f platform-gitops/bootstrap/values.yaml`
  shows both base URLs set to the Service URL; re-render with
  `--set surfacePortalToken.enabled=false` and show `customDomains` still
  present and `workItems` absent; paste both blocks. `helm lint
  platform-gitops/bootstrap`; `validate-manifests.yml` green.
- [ ] T2. No public URL as transport: run
  `grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)' platform-gitops/bootstrap/templates/mctl-platform/mctl-portal.yaml`
  and paste output; only the expected hits remain (VAULT_ADDR, app/backend
  baseUrl, img-src, metadataUrl x3, argoWorkflows.baseUrl, issuers, redirect
  URIs; line numbers shift by the added lines).
- [ ] T3. Empty-variable guard: rendered appConfig has both keys set and
  non-empty.
- [ ] T4. NetworkPolicy: rendered `allow-mctl-api-ingress` has two ingress
  elements; the new one has a single peer with both selectors and
  `ports: [{protocol: TCP, port: 8080}]`.
- [ ] T5. Allowlist check (#3284) green if #3305 has landed.
- Runtime checks (NetworkPolicy both ways, negative authorization,
  fail-closed T4 runtime, pages and customer sign-in, 24 h logs, Cloudflare
  before/after, rollback proof) are run by the lead after merge; the
  implementer runs no pod, port-forward, token or live request.

## Rollback
Revert the PR (one merge commit). `workItems.baseUrl` returns to
`https://api.mctl.ai`, the `customDomains` block disappears (the plugin falls
back to the same public default as today), and root-app prunes the extra
NetworkPolicy element. The lead confirms the rendered appConfig shows
`https://api.mctl.ai`, the work-items page loads, one customer sign-in
completes, and the calls appear on `api.mctl.ai` in Cloudflare.
