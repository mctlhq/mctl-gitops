# Tasks: issue-3279-perf-platform-stop-routing-in-cluster-ca

- [ ] 1. Identify every caller. For each inventory row in the issue, map the
  user agent to a workload: grep `platform-gitops/` (table in design.md),
  read Traefik access logs / target service logs (source pod IP -> pod) for
  the unidentified rows (tg.mctl.ai `node`, tg.mctl.ai ChatGPT-User /
  Perplexity-User / Claude-User, api.mctl.ai `claude-code`, the share of
  ops.mctl.ai not explained by mctl-api), and read code defaults in
  mctl-agents (`orchestrator/temporal/mctl_client.py`), mctl-telegram and
  mctl-api (`ARGOCD_URL` usage). — DoD: every row has a workload or an
  explicit `workload: unidentified` with what was tried.
- [ ] 2. Write `docs/runbooks/in-cluster-service-discovery.md` (convention:
  internal URL from values, never derived from the public URL, in-place
  repoint for pure transport variables, `<DEP>_INTERNAL_URL` sibling when the
  URL is also identity, NetworkPolicy rule per path, `NO_PROXY` for agent
  pods, unchanged service auth, no Traefik/Cloudflare change) and link it
  from `CLAUDE.md`. — DoD: runbook merged.
- [ ] 3. (depends on 1) Add `platform-gitops/governance/in-cluster-edge-calls.yaml`
  (schema `mctl-in-cluster-edge-calls/v1`) with one entry per caller,
  decision `internal|public`, status `planned|blocked|done`, reason for every
  public entry (issuers, audiences, OAuth endpoints, PA `*_ISSUER` /
  `*_RESOURCE`, `SELF_URL`, `MCTL_AUTH_ISSUER`), `tracked_by` for every
  non-done entry; auth.mctl.ai OIDC entries point at #3282; probes and the
  canary are not listed (they are #3280). Add
  `tests/test_in_cluster_edge_calls.py` and wire it into
  `validate-manifests.yml`. — DoD: CI validates the file; the coverage check
  passes against current `platform-gitops/`.
- [ ] 4. (depends on 3) PR A: CWFTs `cwft-mctl-agents-{implement,investigate,run,shepherd}.yaml`
  incident curls use `${MCTL_API_URL}` from the `mctl-platform-config`
  ConfigMap; `cwft-mctl-agents-usage-collector.yaml` `MCTL_API_BASE_URL` ->
  `http://mctl-api.mctl-api.svc.cluster.local:8080`. — DoD: merged, a run of
  each CWFT posts/reads with HTTP 2xx, inventory rows `done`.
- [ ] 5. (depends on 1, 3) PR B: mctl-api `ARGOCD_URL` -> 
  `http://argocd-server.argocd.svc.cluster.local` (or, if task 1 shows it
  builds links, file the mctl-api `ARGOCD_INTERNAL_URL` change and set that
  instead), bump `ROLLOUT_MARKER`, and add `allow-mctl-api-to-argocd-server`
  to `platform-gitops/argocd/templates/networkpolicy.yaml` (ns `mctl-api` AND
  pod `app.kubernetes.io/name: mctl-api`, TCP 8080). — DoD: mctl-api
  Argo CD-backed endpoints (service status) work; `/readyz` green.
- [ ] 6. (depends on 3) PR C: mctl-portal `VAULT_ADDR` and `workItems.baseUrl`
  -> internal; add backstage pod rules to `vault-netpol.yaml` (TCP 8200) and
  `mctl-api-netpol.yaml` (TCP 8080), and update the client lists in both
  header comments. — DoD: portal secret reads and work-items page work.
- [ ] 7. (depends on 3) PR D: coolify-mcp `VAULT_ADDR` -> internal; vault-netpol
  rule for labs AND `instance: labs-coolify-mcp`. — DoD: coolify-mcp Vault
  reads succeed after sync.
- [ ] 8. (depends on 3) PR E: mctl-support `MCTL_API_URL` -> internal,
  `MCTL_AUTH_ISSUER` stays public with a comment. — DoD: a support task
  completes end to end.
- [ ] 9. (depends on 3) PR F: mctl-telegram / mctl-telegram-preview
  `workContext.apiBaseUrl` -> internal; mctl-api-netpol rule for labs AND the
  named instances, TCP 8080. — DoD: work-context calls succeed; no 401/timeout
  in logs.
- [ ] 10. (depends on 1) File one issue per source repo (mctl-agents,
  mctl-api if needed, mctl-telegram, claude-remote) for internal-URL support
  and code defaults; link them as `tracked_by` in the inventory. — DoD:
  issues open, rows `blocked` with links.
- [ ] 11. (depends on 10) PR G: once code support ships, set
  `*_MCP_INTERNAL_URL` (PA alice/tg, claude-remote) and mctl-agents worker
  `MCTL_API_BASE_URL` in values. — DoD: rows `done`.
- [ ] 12. After each rollout, re-run the Cloudflare GraphQL query
  (`httpRequestsAdaptiveGroups`, zone mctl.ai, cluster egress IPs, same
  host/UA) over 7 days and record `requests_7d_after`. — DoD: every
  `internal` row is `done` with a measured drop, or `blocked` with a tracker.

## Tests

- [ ] T1. `tests/test_in_cluster_edge_calls.py` passes; a fixture with a
  public entry missing `reason` and an unlisted `https://api.mctl.ai` value
  both fail.
- [ ] T2. `helm template` of changed charts/values renders; `helm lint
  platform-gitops/helm-charts/base-service` passes; `validate-manifests.yml`
  green.
- [ ] T3. For each new NetworkPolicy, from the admitted pod
  `curl -sS -o /dev/null -w '%{http_code}' <internal-url>/healthz` returns
  200, and from an unrelated labs pod it times out.
- [ ] T4. Unauthenticated call on the internal path returns 401 (mctl-api
  `/api/v1/*`, Vault, argocd-server API), proving auth is unchanged.
- [ ] T5. `git diff` of the series touches no file under Traefik
  (`TLSOption`, entrypoints), Cloudflare (`infrastructure/cloudflare/`) or
  the blackbox probes.

## Rollback

Each migration is its own PR and reverts independently: revert the value
change (and bump mctl-api's `ROLLOUT_MARKER` where applicable) and the caller
goes back to the public hostname, which is never changed by this work. The
added NetworkPolicy rules are additive allows; leaving them in place after a
value revert is harmless, and for `argocd` (prune: false) remove them with
`kubectl -n argocd delete networkpolicy allow-mctl-api-to-argocd-server` if
desired. The inventory file and runbook are documentation plus a CI check;
reverting them affects nothing at runtime.
