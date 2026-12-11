# Tasks: issue-3279-perf-platform-stop-routing-in-cluster-ca

The row ids M1-M22 and O1-O15 refer to the static inventory on the issue
(comment 7457750859). The edge-side answers are in the dynamic half (comment
7457850380). Every migration PR follows the per-caller contract in design.md
§7: pinned evidence, the edge controls it preserves, the transport decision it
relies on, negative authorization tests, a no-fallback check and a rollback.

- [ ] 1. Caller classification and edge controls (read-only). Start from rows
  M1-M22 and the unexplained traffic in the dynamic half.
  - **Classify** every row as one of:
    - `runtime-request` (migrates);
    - `identifier` (issuer, audience, resource);
    - `link-generation`;
    - `outside-in-probe`;
    - `external-client` (the caller is not a cluster workload).

    Only `runtime-request` rows migrate.
  - **Identify** the unidentified user agents (tg `node`, the AI-user UAs on
    tg, api `claude-code`, the rest of ops `Go-http-client`) from Traefik
    access logs or target logs.
  - **Edge controls.** For each target host of a `runtime-request` row, list
    what the public path enforces and how the direct Service call keeps it:
    - Cloudflare Access applications (domain and path);
    - zone WAF, rate-limit and bot rules (including the AS skip rule);
    - Traefik middlewares (forwardAuth, ipAllowList, rateLimit, headers);
    - Host-based routing or tenant derivation inside the application.

    The answer per control is one of: also enforced by the service, not
    applicable (with evidence), or a blocker.
  - **Threat-model preconditions** (design §6). Confirm:
    - Traefik reaches each target backend over plain HTTP today;
    - which namespaces may run `hostNetwork` pods (the tenant chart sets PSA
      `baseline`; check for overrides);
    - no client uses TLS skip-verify.

  — DoD: a table in the runbook with one line per row (class, workload,
  evidence `path:line@sha`, edge controls, verdict); no row left without a
  class.
- [ ] 2. Runbook `docs/runbooks/in-cluster-service-discovery.md`, linked from
  `CLAUDE.md`. It contains:
  - the convention (design §1);
  - the threat model and the owner's decision record (design §6);
  - the per-caller contract (design §7);
  - the task 1 table.

  — DoD: runbook merged.
- [ ] 3. Allowlist reconciliation (depends on 1). This proposal adds **no**
  inventory file of its own. The machine-readable list is #3284's
  `platform-gitops/governance/public-endpoint-dependencies.yaml`.
  - If that file exists, each `runtime-request` row is in it as
    `pending-migration` with `tracked_by: mctlhq/mctl-gitops#3279`, and each
    migration PR removes its own entry.
  - Until it exists, the runbook table is the record, and #3284's initial
    allowlist is generated from it.

  — DoD: the runbook table and the allowlist (if present) agree.
- [ ] 4. PR A, M5 (depends on 1, 2): the incident curls in
  `cwft-mctl-agents-{implement,investigate,run,shepherd}.yaml` use
  `${MCTL_API_URL}` from `mctl-platform-config` (`configMapKeyRef`), not a
  hard-coded URL.
  - If the variable is empty, the leg logs an error and the exit-handler step
    exits non-zero, so a misconfigured ConfigMap is visible in Argo. It never
    falls back to `https://api.mctl.ai`.
  - The usage collector (M4) is **not** in this PR: `usage_ledger.py`
    refuses non-https with a token, so it is code-first (task 10).

  — DoD: the §7 contract; one failed and one succeeded run of each template
  post or resolve with 2xx.
- [ ] 5. PR E, M12 (depends on 1, 2): mctl-support `MCTL_API_URL` ->
  `http://mctl-api.mctl-api.svc.cluster.local:8080`. `MCTL_AUTH_ISSUER` stays
  public, with a comment. — DoD: the §7 contract; a support task completes end
  to end.
- [ ] 6. PR F, M7/M8 (depends on 1, 2): mctl-telegram and
  mctl-telegram-preview `workContext.apiBaseUrl` -> internal. Add an
  mctl-api-netpol rule for `labs` AND the named instances, TCP 8080. — DoD: the
  §7 contract; no 401 or timeout in the work-context logs.
- [ ] 7. PR C1, M15/M16 (depends on 1, 2): Backstage `workItems.baseUrl` and
  `customDomains.baseUrl` -> internal mctl-api, plus an mctl-api-netpol rule
  for the backstage pod, TCP 8080. — DoD: the §7 contract; the work-items and
  custom-domains pages work.
- [ ] 8. PR G1, M18 (depends on 1, 9): mctl-getmatch `TG_MCP_URL` -> the labs
  Service. Two conditions apply:
  - task 1 shows that the tg MCP server does not bind the request to the
    public Host or the OAuth `resource`; otherwise the row becomes
    code-first (task 10);
  - the owner has accepted a transport for tg on #3279 (task 9). The call
    carries an OAuth token, and the 2026-12-06 decision covers mctl-api only.
  — DoD: the §7 contract.
- [ ] 9. **Blocked rows: owner decision required.** The owner's 2026-12-06
  decision covers only mctl-api targets. These rows carry other credentials
  or return secret values:
  - M1: mctl-api to the Argo CD API;
  - M13 and M14: Backstage and coolify-mcp to Vault;
  - M11: mctl-api to mctl-support A2A;
  - M18-M22: getmatch and pa-server to the tg and alice MCP and OAuth
    endpoints.
  - No PR is opened until the owner accepts a transport for them on #3279:
    plaintext under the §6 threat model, or the internal TLS endpoint pattern
    from #3282.
  - Their allowlist and runbook entries stay `pending-migration` with that
    reason.

  — DoD: the decision for each target is linked from the runbook. Then PRs
  B, C2, D, G1 and the values PRs for M11 and M19-M22 follow the §7
  contract.
- [ ] 10. Code-first rows (depends on 1): M2-M4, M6, M9, M11 and M19-M22.
  File one issue per source repo. Each asks for:
  - a configurable internal base URL (never derived from the public URL);
  - `http` allowed only for `*.svc.cluster.local`;
  - fail closed: no retry against the public host when the internal call
    fails.

  — DoD: issues open and linked from the runbook rows.
- [ ] 11. Values PRs for code-first rows (depends on 10, per row): once the
  code ships, set the internal URL, following the §7 contract. Rows whose
  target is not mctl-api (M11, M19-M22) also depend on task 9.
- [ ] 12. Measurement (after each rollout). Re-run the Cloudflare GraphQL
  query (`httpRequestsAdaptiveGroups`, zone mctl.ai, cluster egress, the same
  host and UA) over 7 days and record before and after in the runbook row. —
  DoD: every migrated row shows the drop. Every remaining `runtime-request`
  row is `blocked` with a tracker, and rows of the other classes stay public
  with their class and reason. These numbers are the runtime check that #3284's
  reconciliation table names.

## Tests

- [ ] T1. `helm template` of changed charts and values renders. `helm lint
  platform-gitops/helm-charts/base-service` passes. `validate-manifests.yml`
  is green, including #3284's check once it exists.
- [ ] T2. NetworkPolicy, both ways. For each new rule:
  - from the admitted pod, `curl -sS -o /dev/null -w '%{http_code}'
    <internal-url>/healthz` returns 200;
  - from an unrelated pod in the same namespace and from another namespace, it
    times out.
- [ ] T3. Negative authorization, per migrated caller, on the internal path:
  - no token -> 401;
  - an invalid or revoked token -> 401;
  - where the endpoint is tenant- or principal-scoped, a valid token for
    another tenant or principal -> 403;
  - each result equals what the public path returns for the same request.
- [ ] T4. No public fallback, per migrated caller. Make the internal path fail
  at runtime, outside production. Run the caller's image in a non-production
  pod or namespace (a preview environment or a one-off test pod with the same
  client and config), point it at a non-existent Service or deny its egress
  with a test NetworkPolicy, and exercise one real operation. A rendered
  manifest alone is not evidence.
  - The caller fails visibly: an error log or a non-zero exit.
  - It makes no request to the public host. Show this with the Cloudflare
    query for that window, or with the client's request log.
- [ ] T5. Threat-model preconditions (design §6) are recorded with evidence
  before the first plaintext PR merges:
  - Traefik to backend is plain HTTP for the target;
  - no `hostNetwork` in tenant namespaces;
  - no skip-verify.
- [ ] T6. The series touches no file under Traefik (`TLSOption`,
  entrypoints), Cloudflare (`infrastructure/cloudflare/`) or the blackbox
  probes.

## Rollback

Each migration is its own PR and reverts on its own.
- **What to revert:** the value change, plus mctl-api's `ROLLOUT_MARKER` where
  it applies. The caller goes back to the public hostname, which this work
  never changes.
- **Recorded in every PR:** the exact revert, and caller-side proof that the
  rollback took. The rendered or running config shows the public URL again,
  the caller completes one real operation (for example an incident POST or a
  work-context call) with 2xx, and that request is visible on the public host
  (Cloudflare query or Traefik access log) with no internal-path error. The T3
  codes over the public path match the pre-migration baseline.
- **NetworkPolicy rules** are additive allows. Leaving them after a value
  revert is harmless, but the PR names them so that they can be removed.
- **Runbook and allowlist entries** are documentation plus a CI check.
  Reverting them affects nothing at runtime.
