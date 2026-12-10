# Tasks: issue-3327-spike-edge-argo-cd-internal-api-transpor

- [ ] 1. **E1 caller attribution.** Group argocd-server logs (7 days) by
  peer and path. Run the Cloudflare `httpRequestsAdaptiveGroups` query for
  `ops.mctl.ai` from cluster egress addresses, by user agent and path (same
  method as section 5 of `docs/runbooks/in-cluster-service-discovery.md`).
  Match each path to mctl-api client code pinned `path:line@sha`.
  - DoD: a caller/path/weekly-count table. The jump from about 3.2k/72h
    (header of `platform-gitops/argocd/templates/networkpolicy.yaml`) to
    about 81k/week is explained. Any remainder is listed as unattributed,
    not assigned.
- [ ] 2. **E2 target.** Read live `svc/argocd-server` and the `ops.mctl.ai`
  Ingress in `argocd`, and the live labels of the mctl-api pods in
  namespace `mctl-api`.
  - DoD: the runbook records Service ports and targetPort, appProtocol,
    the Ingress backend port and scheme, and the exact pod label set the
    future policy will select. Each item carries the date and the Argo CD
    version.
- [ ] 3. **E3 client behaviour** (depends on 1). Read the mctl-api Argo CD
  client (start at `cmd/api/main.go:2138@654514096`).
  - DoD: the runbook states:
    - REST or gRPC, and the HTTP version;
    - timeouts and retries;
    - no second base URL;
    - whether http:// is accepted;
    - whether an extra CA can be added without replacing the roots;
    - whether `ARGOCD_URL` is used for anything other than transport.
  - Any gap becomes a filed mctl-api issue, linked from the runbook.
- [ ] 4. **E4 token and RBAC.** Document the account `mctl-api` (`apiKey`
  only), the RBAC lines in `platform-gitops/argocd/values.yaml`, the Vault
  path `platform/mctl-api/argocd-token` and the rotation procedure.
  - DoD: section written. The token is never read or printed.
- [ ] 5. **E5 read-only network and auth probes** (depends on 2).
  - Port-forward 401 checks (no token and a bogus token) on the Service and
    on `https://ops.mctl.ai`.
  - Ephemeral `kubectl run --rm` pods in `mctl-api` and `labs` confirm that
    today's policies refuse the Service path.
  - DoD: codes recorded side by side. Any probe not run is marked "not
    observed".
- [ ] 6. **Edge-controls section for `ops.mctl.ai`.** Classify each control
  with the section 4 classes of the discovery runbook (Cloudflare `seerr`
  exemption at `infrastructure/cloudflare/zones/mctl-ai/firewall.tf:25`, no
  rate limit, Traefik origin allowlist and mTLS, Argo CD RBAC).
  - DoD: every control is answered "also enforced by the service", "not
    applicable" (with evidence) or "blocker".
- [ ] 7. **Transport comparison and recommendation** (depends on 1-6).
  Write the A/B/C table from design.md, with the measured facts filled in.
  Recommend B, reusing `internal-ca.yaml` / `internal-proxy.yaml` from
  `platform-gitops/infra-components/identity/zitadel/`, and state that the
  decision is the owner's on #3279.
  - DoD: the table and the recommendation are in the runbook. There is no
    manifest change.
- [ ] 8. **Migration contract** (depends on 7). Write:
  - the access rule: namespace `mctl-api` AND
    `app.kubernetes.io/name: mctl-api` in one `from` element, the target
    port for A and B, and the policy name and location;
  - T2/T3/T4 and the TLS tests;
  - no fallback;
  - rollback with proof;
  - before/after telemetry queries and the expected after-state;
  - DoD: the contract maps one to one onto section 3 of the discovery
    runbook.
- [ ] 9. **Open the PR** (depends on 1-8). The PR contains:
  - the new `docs/runbooks/argocd-internal-api.md`;
  - the M1 row and the `ops.mctl.ai` line in
    `docs/runbooks/in-cluster-service-discovery.md`, linked to the new
    runbook, with the verdict still "blocked: owner decision";
  - one pointer line in `CLAUDE.md`.
  - DoD: `git diff --stat` shows only those three files, and
    `validate-manifests` is green.

## Tests

- [ ] T1. `git diff --name-only origin/main` lists only
  `docs/runbooks/argocd-internal-api.md`,
  `docs/runbooks/in-cluster-service-discovery.md` and `CLAUDE.md`. No file
  under `platform-gitops/` or `infrastructure/` changed.
- [ ] T2. Baseline negative access, recorded in the runbook: a pod in
  `mctl-api` and a non-argocd-mcp pod in `labs` cannot connect to
  `argocd-server.argocd.svc.cluster.local:80` today.
- [ ] T3. Baseline auth parity, recorded in the runbook: no token and a
  bogus token return the same status code on the Service (port-forward) and
  on `https://ops.mctl.ai`.
- [ ] T4. Every command in the runbook is read-only: a review checklist
  item confirms there is no `apply`, `patch`, `edit`, `delete`, token
  generation or `argocd account generate-token`.
- [ ] T5. Cross-reference check: every `path:line` cited in the runbook
  exists at the pinned commit.

## Rollback

The PR is documentation only. Revert the merge commit to roll it back. No
cluster state is changed, because the probes use port-forward, read-only
`get` and ephemeral `--rm` pods. If an ephemeral probe pod is left behind,
delete it: `kubectl -n <ns> delete pod <name>`. Rollback for the later
migration (repoint `ARGOCD_URL` back, delete the added policies and proxy by
hand because `argocd-self-managed` runs with `prune: false`) is specified in
the runbook. It is not exercised here.
