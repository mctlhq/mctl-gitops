# Tasks: issue-3310-perf-telegram-work-context-and-assistant

- [ ] 1. In `platform-gitops/services/labs/mctl-telegram/values.yaml` (`workContext.apiBaseUrl`, line 581) set `http://mctl-api.mctl-api.svc.cluster.local:8080` with the comment from design.md (internal transport only, token unchanged, empty falls back to the public default) — DoD: value non-empty, comment present, no other line changed.
- [ ] 2. Same change in `platform-gitops/services/labs/mctl-telegram-preview/values.yaml` (line 474) — DoD: as task 1.
- [ ] 3. Append the new, separate `ingress` element to `allow-mctl-api-ingress` in `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`: one `from` peer with `namespaceSelector` `labs` AND `podSelector` (`app.kubernetes.io/name: base-service`, `app.kubernetes.io/instance In [labs-mctl-telegram, labs-mctl-telegram-preview]`), `ports` TCP 8080 only, with a comment naming M7/M8, the `/metrics` exposure and pa-server's exclusion — DoD: `ingress[0]` unchanged; new element is `ingress[1]`; `labs-pa-server` absent.
- [ ] 4. Check whether `platform-gitops/governance/public-endpoint-dependencies.yaml` exists on `main`; if it has M7/M8 entries remove them — DoD: PR states which case applied; #3284 check green if present.
- [ ] 5. Open the PR with the runbook section 3 contract (depends on 1-4) — DoD: body contains pinned evidence (mctl-gitops lines; mctl-telegram `internal/config/config.go:880,1301`, `cmd/server/main.go:338,663`, `internal/workctx/humaninput.go:199`, `internal/assistantregistry/client.go:90` at `51d980908`) stating neither client retries on another base URL; edge controls; transport (owner decision 2026-12-06, PSA `restricted` in `labs`); egress evidence (`allow-cluster-egress` 10.0.0.0/8, `tenants/labs` `allowClusterEgress: true`); `/metrics` note; test outputs below; post-merge checklist for the lead; no runtime check run by the implementer.

## Tests

All static; the implementer runs no pod, port-forward, token or live request.

- [ ] T1. Render: `helm template labs-mctl-telegram platform-gitops/helm-charts/base-service -f platform-gitops/services/labs/mctl-telegram/values.yaml` and the same for `labs-mctl-telegram-preview` with the preview values both succeed; paste the rendered `MCTL_API_BASE_URL` env lines (value `http://mctl-api.mctl-api.svc.cluster.local:8080`) and the pod template labels for both. Render/parse the netpol (e.g. `kubectl apply --dry-run=client -f` or yaml parse) and paste the diff and rendered form. `validate-manifests.yml` green.
- [ ] T2. No public URL as transport: `grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)'` over the touched lines and both rendered envs; no hit is the mctl-api base URL. List remaining hits as out of scope.
- [ ] T3. Empty-variable guard: confirm both `apiBaseUrl` values are non-empty and the T1 render shows the variable present; cite `base-service/values.yaml:306` and `_helpers.tpl:185` for the omit-when-empty behaviour.
- [ ] T4. NetworkPolicy shape: the new rule is a separate `ingress` element, namespace AND pod selectors in one `from` peer, TCP 8080 only, no `labs-pa-server`; the existing element is unchanged (diff shows only additions).
- [ ] T5. Allowlist: result of task 4 recorded in the PR.

Post-merge (lead, not implementer): startup log `mctl_api_base_url` on both pods (`cmd/server/main.go:366,667`); NetworkPolicy both ways (telegram pods 200 on `/healthz`; another `labs` pod and a non-admitted namespace time out); negative authorization on the internal URL (401 no token, 401 bad token, 403 `relay_required` for the surface token without relay headers); T4 no-fallback run of the preview image against a non-existent Service; 24 h logs with no 401/timeouts; Cloudflare before/after on runbook rows M7/M8; allowlist empty for M7/M8.

## Rollback

Revert the PR. `apiBaseUrl: ""` makes the chart omit `MCTL_API_BASE_URL`, so mctl-telegram returns to `https://api.mctl.ai`; the revert also removes the netpol rule (an additive allow, harmless if left). The lead verifies: rendered env without `MCTL_API_BASE_URL`, startup log `mctl_api_base_url` = `https://api.mctl.ai`, human-input polls visible again on `api.mctl.ai` in Cloudflare.
