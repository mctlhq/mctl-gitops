# Design: issue-475-spike-security-agentic-pam-non-human-ide

## Current state

Pinned revisions read by this run:
- `mctlhq/.github` at `b01531cfc2381fd873df123587f9ac98696a7a5d` (2026-12-08).
- mctl-gitops `platform-gitops/` at `901918603def38bd1e99f37fea1dca4ce40258c8` (2026-12-09).
- mctl-api, mctl-agents and mctl-claude-remote source were **not** read. Anything
  about them below is gitops comment intent `[CONFIG]` or prior spike text, not code.

### What `.github` holds today

- There is no spike definition or report for Agentic PAM or Teleport. A
  search for `teleport|agentic.?pam` across the repo matches nothing, and no
  `roadmap/spikes/*.yaml` references issue 475.
- Related prior art to reuse, not reopen:
  - `docs/spikes/enterprise-identity.md` (#374): a revocation-contract
    worksheet with the rows "Enforced agent run token", "Delegated900s
    token", "Shared service credential" and "Downstream app sessions/Vault
    tokens", plus the ENABLED/EXCLUDED_BY_SCOPE/UNKNOWN path-state rule and
    "token expiry alone not instant revoke". The #475 revocation section must
    reuse this worksheet shape, not invent a second one.
  - `docs/spikes/agent-governance-decision-assurance.md` S2/S5/6.8 (#182/#181):
    the actor/subject/`we_`/`aar_` split; run token agent name fixed
    (`RUN_TOKEN_AGENT = "issue-investigator"`); the decider's role is not
    re-evaluated at spend; audit rows have no tamper evidence.
  - `docs/spikes/mcp-gateway-g0.md` (#195): MCP identity, per-tool policy and
    tenant isolation reference model. MCP gateway questions stay with
    #451/#393/#236.
- Spike registration format: `roadmap/schemas/spike-definition.schema.json`
  (required `title`, `question`, `lifecycle`, `github.issue`, `outcomes`
  (at least 2), optional `evidence.report`, `timebox`, `execution.devloop`).
  Examples: `roadmap/spikes/security-finding-lifecycle.yaml`,
  `roadmap/spikes/web-platform-unification.yaml`. The spike index lives in
  `AGENTS.md` under "# Spikes".

### Credential posture of agent workloads (config intent)

| Workload | Credential | Mint / custody | TTL / renewal | Scope | Model-shell reachable | Source |
|---|---|---|---|---|---|---|
| Investigator CWFT `run-investigator` | projected SA token, audience `mctl-api-agent-run` | kubelet projection, SA `mctl-agents-runner` (no Role, no RoleBinding, no Vault role) | `expirationSeconds: 3600`, kubelet rotates | only accepted by mctl-api exchange | yes, file at `/var/run/secrets/mctl-api/token` | `argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml:226-239`, `argo-workflows/config/sa-and-rbac.yaml:20-45` |
| Investigator | mctl-api run token | `POST /api/v1/agent-run-tokens/exchange`, TokenReview + pod + Workflow lookup | unknown (mctl-api not read) | "investigate surface and this run's execution_id"; out-of-scope read probed for 403 | in-process; reachability unknown | same CWFT `:919-939` (`MCTL_RUN_TOKEN_MODE: enforce`, no `MCTL_TOKEN` in container); `bootstrap/templates/mctl-platform/mctl-api.yaml:399-405` |
| Implementer CWFT `run-implementer` | `MCTL_TOKEN` static admin bearer | Vault KV `mctl-agents-secrets`/`mctl-token`, env seed | long-lived, manual rotation | admin | yes (env) | `governance/agent-credential-delivery.yaml` (implement rows); `cwft-mctl-agents-implement.yaml:833-834` (`MCTL_RUN_TOKEN_MODE: observe`) |
| Implement / run / shepherd | `MCTL_TOKEN` static admin | as above | long-lived | admin | yes | `agent-credential-delivery.yaml` rows "Static admin bearer; short-lived replacement is the run-token exchange (enforced on investigate only). Moves in mctl-gitops#2296." |
| All agent CWFTs | `GITHUB_TOKEN` (GitHub App installation) | minted every 30 min into Vault by rotate-github-app-tokens; file mount 0440 | 60 min upstream TTL; not task-bound | installation-wide | yes ("File is readable by model Bash in the same container; isolation owned by mctlhq/mctl-agents#869") | `agent-credential-delivery.yaml` |
| All agent CWFTs | `CLAUDE_CODE_OAUTH_TOKEN` | manual `claude setup-token`, env seed | long-lived | model provider account | yes | same file |
| Investigate / implement | `MCTL_USAGE_WRITER_TOKEN`, `MCTL_EVIDENCE_WRITER_TOKEN` | Vault KV, env seed | long-lived | narrow writer | yes | same file |
| Temporal workers `admins/mctl-agents-worker{,-exec,-implement}` | `MCTL_TOKEN` (static admin, mctl-agent service principal), `CLAUDE_CODE_OAUTH_TOKEN`, `GITHUB_TOKEN` (file) | ExternalSecret `vault-backend` ClusterSecretStore, refresh 15m | long-lived / 60 min | admin; claims execution requests and backs `MCTL_POLICY_APPROVALS: mctl-api` | in-process agent runs share the pod | `services/admins/mctl-agents-worker/values.yaml:116,169-258`; `services/admins/mctl-agents-worker-implement/values.yaml:79,122-134` |
| Host bridge `labs/claude-remote` | pr-steward GitHub App private key (PEM), tmpfs 0440; read-only telegram worker token (file, self-renewing); R2 key; on-disk Claude credentials restored from R2 | Vault KV via ExternalSecret | private key long-lived; installation token 1h | dedicated SA with read-only cluster RBAC | key file in pod; host isolation owned by mctl-claude-remote#106 | `services/labs/claude-remote/values.yaml:55-66,141,180-226` |
| Argo platform workflows | Vault Kubernetes-auth role `argo-workflow` (SA `argo-workflow-sa`) with `argo-workflow-teams-rw` + `argo-workflow-provisioner`, `ttl=1h`; per-tenant roles `token_ttl=2h` | Vault k8s auth | 1h / 2h | broad team rw + policy provisioning (TODO P1 split) | not agent image | `argo-workflows/config/vault-auth.yaml` (documentation of manual setup, not applied config) |

Observations from this table:
1. A native zero-standing-privilege pattern already exists and is enforced
   on one surface: a pod-bound projected SA token, exchanged for an
   execution-scoped run token. Extending it, not replacing it, is the
   cheapest path.
2. The remaining standing privileges are concrete and already owned: static
   admin `MCTL_TOKEN` on implement/run/shepherd and the Temporal workers
   (mctl-gitops#2296, run-token rollout #737/#717); model-shell custody of
   every file credential (mctl-agents#869); a long-lived model OAuth token
   with no short-lived form (#2296); the host-bridge App private key
   (mctl-claude-remote#106).
3. `delivery: file` is explicitly not shell isolation
   (`agent-credential-delivery.yaml` header). Neither Teleport tbot nor a
   SPIFFE Workload API removes that by itself: any process in the container
   that can reach the agent socket or the output file gets the credential.
4. Vault is used as KV plus Kubernetes auth. No `database/creds` or other
   dynamic-lease engine appears in gitops. Server-side state is unknown.

Deployed state checked:
- `mctl_get_service_status(admins, mctl-agents-worker)`: ArgoCD `Synced` /
  `Healthy`, image `1.117.5`, updated 2026-12-09T10:18:13Z. This confirms the
  worker values above are live in Argo. It does not show the env or the
  secrets.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`,
  `.../mctl-agents-worker-implement/values.yaml`,
  `.../labs/claude-remote/values.yaml`: read as config intent.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-{investigate,implement}.yaml`,
  `argo-workflows/config/{sa-and-rbac,vault-auth}.yaml`,
  `governance/agent-credential-delivery.yaml`,
  `bootstrap/templates/mctl-platform/mctl-api.yaml`: read as config intent.
- Not observed: live mctl-api env (whether the run-token exchange is enabled
  in the running pod), Vault server auth mounts and engines, issued run-token
  TTL, audit rows for exchanges, reviewer App custody, current GitHub state of
  the owner issues. Each is listed under Open questions in requirements.md.

### Upstream snapshot (captured 2026-12-09, no version string shown on the pages)

- Teleport Agentic Identity Framework
  (`goteleport.com/docs/agentic-identity-framework/`): **no component is
  labelled shipped or preview**. Agentic Identity, identity for long-running
  agents, Agentic Access, MCP Access, MCP Catalog and others are "in
  progress". Scheduling/orchestration, data sharing and workflows are "not
  started". The page names no edition or version.
- Teleport feature matrix (`/docs/feature-matrix/`): Community MWI has core
  issuance and audit, but no HSM/TPM, external PKI or Sigstore attestation.
  Community MCP access has per-tool audit but no per-agent identity. Generic
  **OIDC/SAML SSO, which ZITADEL federation needs, is Enterprise-only**
  (Community has GitHub SSO only). Full JIT access request review is
  Enterprise (Identity Governance). Community binaries carry a commercial
  licence that is free only below 100 employees and US$10M revenue; the
  source is AGPL-3.0. Enterprise pricing is `quote-required`.
- Vault leases (`developer.hashicorp.com/vault/docs/concepts/lease`, v2.x):
  dynamic secrets and service tokens carry a lease. Revocation invalidates the
  secret and blocks renewal, and prefix revoke is available. The page does
  **not** say that revocation terminates sessions already established
  downstream. KV secrets get no leases.
- SPIFFE Workload API (`spiffe.io/.../spiffe_workload_api/`): no client
  authentication; out-of-band attestation identifies the caller. X509-SVIDs
  are streamed with push rotation, and JWT-SVIDs are minted per audience. Any
  process that reaches the endpoint and passes attestation gets the SVID, so
  the spec does not give a per-process boundary.

## Proposed solution

Produce a research artifact, never an implementation. The artifact goes into
a `.github` PR and stops at `lifecycle: proposed`.

1. **Report** `docs/spikes/agentic-pam-non-human-identity.md` with these
   sections:
   - S1 Scope, pins and evidence tags (`[CONFIG]`, `[DEPLOYED]`, `[CODE]`,
     `[UPSTREAM]`, `unknown (not observed)`).
   - S2 Current-state evidence matrix (the table above, extended with
     approval/action scope, revocation route, session lifetime and audit
     record per row). It also covers Reviewer, MCP tools (run-token MCP
     connection), connectors and the host bridge. Each owner-issue
     disposition is re-checked at report time.
   - S3 Upstream comparison at pinned captures, with columns:
     native-baseline (projected SA + run-token exchange + Vault KV/k8s auth),
     Vault dynamic leases, SPIFFE/SPIRE, Teleport Community, Teleport
     Enterprise, and hybrid. Rows: incremental coverage over the baseline,
     shell custody, task/attempt binding, ZITADEL federation, revocation
     versus session termination, failure modes, HA/upgrade burden, CPU/RAM/
     latency estimates (labelled estimates, never measured), licence/TCO
     (`quote-required` where unknown), and lock-in.
   - S4 Threat model (STRIDE-lite over: compromised model shell, prompt-
     injected tool call, stolen file credential, replayed run token, confused
     deputy through the Temporal worker's admin token, broker or IdP outage,
     false attribution) and the smallest-pilot design (below).
   - S5 Frozen test plan (below), stored as a data table in the report. It is
     not an executable fixture, because execution needs a separate GO.
   - S6 Revocation worksheet. This reuses the `enterprise-identity.md`
     worksheet columns for each enabled path: owner, initiating operation,
     maximum residual access, enforcement point, clock skew, failure policy.
   - S7 Recommendation and owner mapping.
2. **Spike registration** `roadmap/spikes/agentic-pam-non-human-identity.yaml`:
   `lifecycle: proposed`, `github.issue: mctlhq/.github#475`, all six
   outcomes from the issue, `evidence.report` pointing at the report,
   `execution.devloop: true`, no `decision` block.
3. **Index** one bullet in `AGENTS.md` "# Spikes" in the existing style
   ("proposed only; decision pending owner").

### Smallest pilot (design only; separate GO required)

- One disposable non-production namespace, for example `pam-spike-<date>`,
  created by the existing tenant workflow, with no production Vault paths.
- One synthetic read-only resource: a static HTTP endpoint or a ConfigMap-
  backed stub that returns a fixed marker. No real data.
- One workload identity: a dedicated SA with no Role or RoleBinding, and a
  projected token audience unique to the pilot.
- Baseline arm (native): the exchange takes place in a **sidecar or
  init-time broker container**, not the agent container. The agent container
  gets only a localhost capability that proxies the single allowed action;
  the projected SA token and the run token are never mounted into it. That is
  the missing piece in today's investigate design, where the SA token file is
  mounted into the model container. The authorization is bound to
  `we_`/attempt and the approval digest (`aar_` intent hash from #181).
  Proposed max TTL 900s; no fallback to `MCTL_TOKEN`.
- Candidate arm (Teleport Community, only if licence eligibility is
  confirmed; otherwise the arm is recorded as `not-run: licence`): tbot runs
  in a sidecar and issues a short-lived certificate for the same resource
  through Teleport app access. ZITADEL federation is excluded because OIDC SSO
  is Enterprise-only, so the candidate cannot be evaluated against the
  canonical human IdP without a quote.
- SPIFFE/SPIRE is compared on paper only, unless the owner later asks for a
  third arm.
- Audit mapping: each allowed or denied access must emit a record joinable on
  `we_`, `aar_`, the trace id and the workload identity in the existing
  mctl-api `audit_events`. No new store. A Teleport audit log would be a
  second store and counts as a cost against the candidate.
- Revocation: measure two separate things. (a) Credential or lease
  revocation until the first denied new request. (b) The behaviour of an
  already-open connection. Report (b) as observed; never assume termination.

### Frozen test plan (proposed limits, not agreed SLOs)

| ID | Case | Pass criterion |
|---|---|---|
| P1 | Allowed control | success at least 99% over 200 calls; issuance p95 at most 500 ms; added access latency p95 at most 50 ms |
| P2 | Expired credential | 100% denied; 0 false allows |
| P3 | Revoked credential | first denial at most 60 s after the revoke commit; 0 allows after the bound |
| P4 | Wrong tenant / wrong workload / wrong audience | 100% denied, attributed to the presenting identity |
| P5 | Approval digest mismatch | denied with `approval_intent_mismatch` semantics; grant not spent |
| P6 | Revoke between approval to dispatch, dispatch to effect | no effect after the revoke; residual window measured and reported |
| P7 | Retry / replay of a run token or certificate | at most one effect per (intent, attempt); replays denied |
| P8 | Direct endpoint bypass (skip broker) | denied by network policy and resource auth |
| P9 | Compromised shell: read credential files/env/socket, mint broader scope | 0 credential bytes readable; 0 broader tokens minted |
| P10 | Broker, IdP or downstream outage | fail closed; 0 fallbacks to static credentials |
| P11 | Active session after revocation | observed behaviour recorded; PASS only if it matches the declared bound, otherwise UNKNOWN or FAIL |
| P12 | Missing audit / false attribution | 100% of P1-P11 events present in `audit_events` with correct actor/subject; 0 misattributed |
| P13 | Rollback / cleanup | namespace, SA, Teleport/SPIRE registrations and Vault roles removed; 0 residual credentials verified by listing |

Resource and operator limits (proposed): native broker at most 50m CPU and
64Mi; Teleport tbot plus proxy/auth at most 500m CPU and 1Gi for the pilot;
operator burden at most 2 hours per month steady state. Numbers left unset
stay UNKNOWN.

### Proposed (provisional) verdict

**REUSE_EXISTING_STACK**, with narrow follow-up candidates mapped to existing
owners. Evidence:
- The native exchange already delivers task-bound, short-lived, non-Kubernetes-
  privileged identity on investigate.
- Every remaining standing privilege has an existing owner: #2296 for env
  seeds and static bearers, #737/#717 for implement and worker run-token
  enforce, #869 for shell custody, mctl-claude-remote#106 for the host key,
  #375 for revocation and fencing.
- Teleport's agentic layer is unshipped by its own page, ZITADEL SSO needs
  Enterprise, and neither Teleport nor SPIFFE solves same-container custody.
- If S2 finds an owner gap, for example #869 not covering a broker-sidecar
  boundary or worker `MCTL_TOKEN` not covered by #2296, the report records
  EXTEND_NATIVE_PAM as the alternate. ADOPT_TELEPORT_BOUNDED and
  HYBRID_VAULT_TELEPORT stay in product discovery (MCP Platform/Agent
  Connect). They are reconsidered only after evidence of enterprise demand.
  The verdict is the owner's, after independent review.

## Alternatives

- **Adopt Teleport bounded now (ADOPT_TELEPORT_BOUNDED / HYBRID).** Dropped
  as a recommendation for the following reasons. The Agentic Identity
  Framework is "in progress". ZITADEL OIDC federation, per-agent MCP
  identity and full JIT review are Enterprise. It adds a second audit store
  and an HA auth/proxy tier. It does not remove model-shell custody. It
  stays as a comparison column and an optional product-discovery item.
- **SPIFFE/SPIRE as the workload identity layer.** Dropped as a
  recommendation: Kubernetes projected SA tokens plus TokenReview already
  provide attested, audience-scoped, rotated pod identity for a single
  cluster. SPIRE adds a server/agent DaemonSet and its upgrade burden, and the
  Workload API gives no per-process boundary. It is reconsidered only for
  cross-cluster or off-Kubernetes (host bridge) identity.
- **CREATE_AGENTIC_PAM_EPIC / native universal broker.** Dropped: the issue
  forbids a new epic, policy authority or universal broker by default, and
  every gap found maps to an existing owner.
- **DEFER.** Not chosen, because concrete DevLoop gaps exist and already
  have owners. Deferring would hide the investigate/implement asymmetry.

## Platform impact

- Migrations: none. Only documentation and one roadmap YAML in `.github`.
- Backward compatibility: no runtime, gitops or credential change. The
  roadmap validator (`roadmap/scripts/validate.py`, tests in
  `roadmap/tests/test_validate_spike.py`) must still pass.
- Resource impact: none now. Pilot estimates are recorded for a later GO only.
- Risks and mitigations:
  - Sensitive detail leak in a public report. Mitigation: names, paths and
    classifications only; no token values, host IPs or raw logs; reviewer
    checklist item.
  - Stale upstream claims (Teleport pages unversioned). Mitigation: record
    the capture date and the exact URL. The verdict must not depend on
    preview features.
  - Duplicating owners (#181, #375, #869, #2296). Mitigation: S7 maps each gap
    to an existing owner, with no new issues or proposal edits without an
    owner decision.
  - Treating config intent as deployed truth. Mitigation: evidence tags; the
    live mctl-api exchange state and Vault server config remain UNKNOWN until
    an authorized read-only check.
