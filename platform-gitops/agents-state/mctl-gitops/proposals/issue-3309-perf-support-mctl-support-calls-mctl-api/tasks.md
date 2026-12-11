# Tasks: issue-3309-perf-support-mctl-support-calls-mctl-api

- [ ] 1. Confirm the mctl-api Service name and port — DoD: the PR quotes the
  rendered Service from `helm template mctl-api` of the mctl-api chart at the
  pinned `ddb6f57e` (namespace `mctl-api`, port 8080), or, if that cannot be
  rendered, cites `argo-workflows/config/mctl-platform-config.yaml:34` and
  runbook line 179 and says the render was not possible.
- [ ] 2. Edit `platform-gitops/services/admins/mctl-support/values.yaml:86` to
  `MCTL_API_URL: "http://mctl-api.mctl-api.svc.cluster.local:8080"` and add the
  comment above it (internal transport for REST and MCP; issuer stays public as
  an identifier, `agent_card.py:34,77-81@f16c86589`; rollback line) (depends
  on 1) — DoD: `MCTL_AUTH_ISSUER` unchanged; 2-space YAML; no other line changed.
- [ ] 3. Update row M12 in `docs/runbooks/in-cluster-service-discovery.md` to
  record the migration in PR E (#3309), leaving the Cloudflare counts for the
  lead (depends on 2) — DoD: row status updated, no other row changed.
- [ ] 4. If `platform-gitops/governance/public-endpoint-dependencies.yaml`
  exists on `main`: remove the `MCTL_API_URL` pending-migration entry for
  `services/admins/mctl-support/values.yaml`; set the `MCTL_AUTH_ISSUER` entry
  to `oidc-issuer` if still pending-migration (depends on 2) — DoD: the #3284
  check is green, or the PR states the file is not on `main` yet.
- [ ] 5. Write the PR body (depends on 2-4) — DoD: it includes the T1 render
  lines, the grep output, the line references showing both clients use the one
  base URL with no retry on another base URL (mctl-support `config.py:310`,
  `__main__.py:32`, `app.py:87`, `agent/mcp_client.py:42@f16c86589`), the
  NetworkPolicy statement with the T2 gap, the `/metrics` note from runbook
  line 179, the transport decision reference, and the lead's post-merge
  checklist (T2, T3, T4 runtime, end to end, Cloudflare 24h, allowlist, R).

## Tests
- [ ] T1. `helm template t platform-gitops/helm-charts/base-service -f
  platform-gitops/services/admins/mctl-support/values.yaml | grep -A1
  'MCTL_API_URL\|MCTL_AUTH_ISSUER'` shows
  `http://mctl-api.mctl-api.svc.cluster.local:8080` and `https://api.mctl.ai`;
  paste the lines. `validate-manifests.yml` is green.
- [ ] T2. `grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)'
  platform-gitops/services/admins/mctl-support/values.yaml` returns only
  `SUPPORT_PUBLIC_URL`, `MCTL_AUTH_ISSUER`, the audience comment and the new
  issuer comment, each classified in the PR; no `MCTL_API_URL` hit.
- [ ] T3. Empty-variable guard: the rendered value is non-empty; the PR cites
  `config.py:310@f16c86589` (absent -> public default, empty -> used as-is and
  fails). No unit test required.
- [ ] T4. `git diff --stat` shows no change under
  `bootstrap/templates/mctl-platform/*netpol*`.
- [ ] T5. Post-merge (lead only, not the implementer): T2 NetworkPolicy both
  ways, T3 negative authorization (401/401/401 with matching
  `WWW-Authenticate`/403), T4 no public fallback at runtime, end-to-end support
  task with mctl-api logs showing the pod IP, Cloudflare 24h counts on row M12.

## Rollback
Revert the PR (or set `MCTL_API_URL` back to `https://api.mctl.ai`); Argo CD
rolls the pods back to the public path. The lead confirms the rendered env
shows `https://api.mctl.ai`, one support task completes, and its `whoami` and
`/mcp` calls appear on `api.mctl.ai` in Cloudflare.
