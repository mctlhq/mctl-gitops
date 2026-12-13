# Design: issue-475-spike-security-agentic-pam-non-human-ide

Revision 2 under the owner's GO_RESEARCH revision 2 (2026-12-13). This
replaces the 2026-12-09 proposal. It defines the evidence method, the
comparison frame, the pilot design and the frozen test plan. Under the
public-content rule it does not publish per-workload privilege levels,
credential custody or reachability, or unremediated weaknesses; where such
values exist they are "withheld under the public-content rule", which is not
the same as absent or safe.

## Current state

Pinned revisions read by this run:
- `mctlhq/.github` at `e0a8e6bbc46004614eba40a3c0e13643662b992f` (2026-12-12).
- mctl-gitops at `8ed94962abc1bc32a44972b0c890885f1a7177b2` (2026-12-12),
  `platform-gitops/` only.
- mctl-api, mctl-agents and mctl-claude-remote source: not read in this run.

### `.github` today

- No spike definition or report for Agentic PAM, Teleport or #475 exists in
  `roadmap/spikes/` or `docs/spikes/`.
- Spike format: `roadmap/schemas/spike-definition.schema.json` (required
  `apiVersion`, `kind`, `metadata.{name,owner}`, `spec.{title,question,
  lifecycle,github.issue,outcomes}`; `github.issue` is an `issueRef` object,
  as in `roadmap/spikes/security-finding-lifecycle.yaml`:
  `issue: {repository: mctlhq/.github, number: 209}`). Validation lives in
  `roadmap/scripts/` with tests in `roadmap/tests/`. The spike index is the
  "# Spikes" section of `AGENTS.md`.
- Prior art to reuse, not reopen: `docs/spikes/enterprise-identity.md`
  (#374, revocation worksheet with ENABLED / EXCLUDED_BY_SCOPE / UNKNOWN path
  states and "token expiry alone is not instant revoke"),
  `docs/spikes/agent-governance-decision-assurance.md` (#182/#181,
  actor/subject, `we_` execution and `aar_` grant identifiers),
  `docs/spikes/mcp-gateway-g0.md` (#195, MCP identity and per-tool policy),
  `docs/spikes/agent-connect-native-mcp.md` (#453).
- `AGENTS.md` "PR reviewers": independent review is Claude plus Codex; agy is
  retired.

### Evidence sources for the matrix (config intent)

- `platform-gitops/governance/agent-credential-delivery.yaml`: names-only
  inventory, one entry per (cwft, template, credential env name), validated
  by `scripts/validate-agent-credential-delivery.py`. It is the row seed for
  the Argo-template workloads.
- `platform-gitops/argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml`
  (projected token volume near lines 228-239; `MCTL_RUN_TOKEN_MODE` near
  line 938) and `cwft-mctl-agents-implement.yaml` (projected token near lines
  220-231; `MCTL_RUN_TOKEN_MODE` near line 833): both declare a projected
  ServiceAccount token with audience `mctl-api-agent-run` and
  `expirationSeconds: 3600` for the mctl-api run-token exchange; the mode
  values differ between the two templates.
- `platform-gitops/services/admins/mctl-agents-worker{,-exec,-implement}/values.yaml`
  and `services/labs/claude-remote/values.yaml`: ExternalSecret declarations
  (names only are used here).
- `platform-gitops/argo-workflows/config/sa-and-rbac.yaml`,
  `argo-workflows/config/vault-auth.yaml`: ServiceAccount and Vault
  Kubernetes-auth intent.
- `platform-gitops/argo-workflows/cluster-templates/wft-create-tenant.yaml`:
  relevant for the pilot only (see below).

### Matrix rows (one workload, one credential per row)

Rows are listed by workload and credential name. All value columns are
filled by task 2 with sources and tags; sensitive columns stay withheld in
public artifacts.

Argo templates (from `agent-credential-delivery.yaml`):
- `cwft-mctl-agents-investigate` / `run-investigator`: `GITHUB_TOKEN`;
  `CLAUDE_CODE_OAUTH_TOKEN`; `MCTL_USAGE_WRITER_TOKEN`;
  `MCTL_EVIDENCE_WRITER_TOKEN`; projected SA token (audience
  `mctl-api-agent-run`); mctl-api run token (exchange result).
- `cwft-mctl-agents-investigate` / `notify-telegram`: `TG_BOT_TOKEN`;
  `TG_CHAT_ID`; `MCTL_TOKEN`.
- `cwft-mctl-agents-implement` / `run-implementer`: `GITHUB_TOKEN`;
  `CLAUDE_CODE_OAUTH_TOKEN`; `MCTL_TOKEN`; `MCTL_USAGE_WRITER_TOKEN`;
  `MCTL_EVIDENCE_WRITER_TOKEN`; projected SA token; mctl-api run token.
- `cwft-mctl-agents-implement` / `notify-telegram`: `TG_BOT_TOKEN`;
  `TG_CHAT_ID`; `MCTL_TOKEN`.
- `cwft-mctl-agents-shepherd` / `run-shepherd`: `GITHUB_TOKEN`;
  `CLAUDE_CODE_OAUTH_TOKEN`; `MCTL_TOKEN`; `MCTL_USAGE_WRITER_TOKEN`;
  `MCTL_EVIDENCE_WRITER_TOKEN`.
- `cwft-mctl-agents-shepherd` / `notify-telegram`: `TG_BOT_TOKEN`;
  `TG_CHAT_ID`; `MCTL_TOKEN`.
- `cwft-mctl-agents-reconcile` / `run-reconcile`: `GITHUB_TOKEN`; plus its
  `notify-telegram` rows.
- `cwft-mctl-agents-run` / `run-orchestrator`: `GITHUB_TOKEN`;
  `CLAUDE_CODE_OAUTH_TOKEN`.
- `run-incident-responder`: `GITHUB_TOKEN`; `CLAUDE_CODE_OAUTH_TOKEN`;
  `MCTL_TOKEN`; plus its `notify-telegram` rows.
- `cwft-mctl-agents-scout` / `scout`: `GITHUB_TOKEN`;
  `CLAUDE_CODE_OAUTH_TOKEN`; `SCOUT_TELEGRAM_BOT_TOKEN`;
  `SCOUT_TELEGRAM_CHAT_ID`; plus its `notify-telegram` rows.
- `cwft-mctl-agents-usage-collector` / `collect-usage`: `GITHUB_TOKEN`;
  `MCTL_USAGE_WRITER_TOKEN`; plus its `notify-telegram` rows.

Long-running services (ExternalSecret declarations):
- `admins/mctl-agents-worker`: `MCTL_TOKEN`; `CLAUDE_CODE_OAUTH_TOKEN`;
  `GITHUB_TOKEN`.
- `admins/mctl-agents-worker-exec`: `MCTL_TOKEN` (other declarations to be
  enumerated by task 2).
- `admins/mctl-agents-worker-implement`: `MCTL_TOKEN` (other declarations to
  be enumerated by task 2).
- `labs/claude-remote` (host bridge): object-store access key; object-store
  secret key; GitHub App private key; cache password; telegram MCP worker
  token. Host isolation is owned by mctl-claude-remote#106.

Surfaces whose rows task 2 must establish from source not read here:
Reviewer (Claude `claude-review.yml`, Codex `codex-review.yml`), MCP tools
called by agent runs, connectors, and Argo platform workflows that use Vault
Kubernetes auth.

Columns per row: principal; tenant; run/attempt binding; target resource;
mint; custody (withheld); TTL and renewal; approval and action scope;
privilege level (withheld); revocation route; session lifetime; enforcement
point; audit record; owner issue; evidence tag and source for each cell.

The inventory header itself states that file delivery is not shell isolation
and that only one credential class is short-lived. The matrix restates those
as `[CONFIG]` facts with their owners (mctl-agents#869, mctl-gitops#2296);
it does not treat file delivery as isolation or as short-lived credentials.

Deployed state checked:
- `mctl_get_service_status(admins, mctl-agents-worker)`: Argo CD `Synced` /
  `Healthy`, image tag `1.117.5`, updatedAt 2026-12-13T00:29:52Z. Per the
  owner correction this shows neither effective environment, credential
  custody nor runtime behaviour; those stay `unknown (not observed)`.
- `$MCTL_GITOPS_ROOT/governance/agent-credential-delivery.yaml`: read for
  row names (config intent, names only).
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-{investigate,implement}.yaml`:
  projected token audience and TTL, run-token mode lines (config intent).
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker{,-exec,-implement}/values.yaml`,
  `services/labs/claude-remote/values.yaml`: ExternalSecret key names only.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/wft-create-tenant.yaml`:
  steps `validate`, `check-namespace`, `check-applications`,
  `create-vault-policy` (Vault policies `tenant-<t>`, `eso-tenant-<t>`,
  `eso-tenant-<t>-preview`; Kubernetes-auth roles
  `argo-workflow-tenant-<t>`, `eso-tenant-<t>`, `eso-tenant-<t>-preview`),
  `commit-to-git` (tenant files and Argo CD RBAC), `refresh-tenants-appset`,
  `wait-for-tenant-ready`.
- Not observed: live pod environment of any workload, mctl-api settings and
  run-token TTL, Vault server mounts and engines, audit rows, reviewer
  credential handling, GitHub dispositions of owner issues, upstream pages in
  this run. Each is `unknown (not observed)` and listed under Open questions
  in requirements.md.

## Proposed solution

A research artifact only. The proposal itself is the public research design.
Any later report is a local, unpushed commit reviewed by Claude and Codex at
its exact SHA and pushed only after a separate owner GO.

### 1. Evidence matrix method
- One row per (workload, credential) as listed above; rows never merged.
- Every cell carries a source (repo, SHA, path:line, or tool call) and a tag:
  `[CONFIG]`, `[CODE]`, `[DEPLOYED]`, `[UPSTREAM]`, `unknown (not observed)`.
- `[DEPLOYED]` requires a direct observation of the property itself (for
  example the run-token exchange response shape or an audit row). Argo
  sync/health and image tags never qualify for environment, custody or
  runtime behaviour.
- Public version: privilege level, custody and reachability columns show
  "withheld under the public-content rule"; generalized findings (for
  example "N rows depend on a long-lived credential class, owned by X") are
  allowed only if they do not identify an unremediated weakness on a named
  workload. The full matrix stays in the owner's private channel.

### 2. Comparison frame (pinned)
Columns: native baseline (projected SA token + mctl-api run-token exchange +
Vault KV/Kubernetes auth + GitHub App installation tokens + `aar_` grants),
Vault dynamic secrets and leases, SPIFFE/SPIRE, Teleport Community, Teleport
Enterprise, hybrid Vault + Teleport.

For each column: release and edition, exact URL, capture date. Rows: bot or
workload attestation method; credential TTL and renewal; task/attempt binding
support; per-tool MCP enforcement (allow/deny at proxy versus audit only);
SSH, Kubernetes and database session recording and termination on revoke;
JIT access requests; OIDC/SAML federation with ZITADEL; same-container
custody (does the design keep bytes out of the model shell); revocation of
credential versus termination of session; audit store (existing mctl-api
audit versus a second store); failure modes; HA and upgrade burden;
CPU/RAM/latency (estimate unless measured); licence and TCO
(`quote-required` where unpublished); lock-in; incremental coverage over the
native baseline. Agentic Identity Framework components are recorded with the
status the pinned page gives (shipped, preview, in progress, not started).

### 3. Threat model
Assets: credentials in the matrix, grants (`aar_`), execution records
(`we_`), downstream effects. Actors: compromised or prompt-injected model
shell, stolen credential holder, replaying client, confused deputy through a
long-running worker, broker or IdP outage, false attribution. Each threat
maps to test cases below and to an existing owner.

### 4. Smallest pilot (design only; separate owner GO to execute)
Setup (namespace-only): an operator with existing rights creates one
namespace `pam-spike-<date>` with a default-deny NetworkPolicy, one
ServiceAccount with no Role or RoleBinding, and one synthetic read-only
resource (a stub HTTP service returning a fixed marker). It does **not** run
`wft-create-tenant`, so no Vault policy, Vault Kubernetes-auth role, tenant
file or Argo CD RBAC commit is created. If the owner prefers the tenant
workflow, the cleanup list must include the three Vault policies, the three
Kubernetes-auth roles and the gitops commits named under "Deployed state
checked", reverted through `wft-delete-tenant-safe.yaml` plus verification
by listing.

Arms, each with explicit check points:

| Property | Native arm | Teleport arm | SPIFFE/SPIRE |
|---|---|---|---|
| Identity | projected SA token, pilot-unique audience, in a broker sidecar; the agent container gets only a localhost capability for one action | tbot in a sidecar issuing a short-lived certificate for app access to the stub | paper only unless the owner adds an arm |
| Attempt binding checked at | mctl-api exchange (pod + Workflow lookup to `we_`/attempt), re-checked at the broker per call | Teleport bot role/labels; attempt binding `UNKNOWN` unless tbot can carry an attempt claim the stub checks | `UNKNOWN` |
| Approval grant (`aar_`) checked at | mctl-api spend path (#181) | not native; must be checked by the stub or a policy hook, else `UNKNOWN` | `UNKNOWN` |
| Approval intent digest checked at | separate field compared by mctl-api against the grant's recorded digest at spend and at effect | same as grant: external check or `UNKNOWN` | `UNKNOWN` |
| Audit checked at | existing mctl-api audit records joined on `we_`, `aar_`, intent digest, trace id | Teleport audit log (a second store, cost against the arm) plus join to mctl-api records, else `UNKNOWN` | `UNKNOWN` |
| Max TTL (proposed) | 900 s | 900 s | n/a |
| Fallback | none; no static bearer mounted | none | n/a |

The Teleport arm runs only if licence eligibility is confirmed; otherwise
it is recorded `not-run: licence`. ZITADEL federation is assessed from the
pinned feature matrix, not from a trial.

### 5. Frozen test plan (all limits "proposed, not an agreed SLO")

Definition: one operation is one (intent digest, attempt id, idempotency
key) tuple. Repeated allowed calls with distinct idempotency keys are
distinct operations; a repeat of the same tuple is a replay.

Revocation reconciliation: "no effect after revoke" applies to operations
whose authorization check happens after the revoke has propagated. The
propagation bound is the 60 s window; inside it a new operation may still be
allowed and is counted, not hidden. In-flight operations and open sessions
have their own limits.

| ID | Case | Proposed limit | Pass criterion |
|---|---|---|---|
| P1 | Allowed control | success >= 99% of 200 calls; issuance p95 <= 500 ms; added access latency p95 <= 50 ms | all three met |
| P2 | Expired credential | 0 allows in 200 attempts | 100% denied |
| P3a | New operation after revoke | first denial <= 60 s after revoke commit; 0 allows after 60 s | both met |
| P3b | Operation in flight at revoke | completes or aborts within 30 s; 0 effects started after 60 s | both met, outcome recorded |
| P3c | Open session at revoke | session bound 300 s: terminated or unusable within 300 s | observed termination <= 300 s; otherwise FAIL or `UNKNOWN` |
| P4 | Wrong tenant / workload / audience credential | 0 allows in 200 attempts per variant | 100% denied, attributed to presenter |
| P5 | Approval intent digest mismatch | 0 effects; grant not spent in 50 attempts | both met |
| P6 | Revoke between approval and dispatch, dispatch and effect | 0 effects whose check follows propagation (P3a bound) | met, residual window reported |
| P7 | Retry / replay of same tuple | <= 1 effect per tuple over 50 replays | met |
| P8 | Direct endpoint bypass | 0 successful calls in 50 attempts | met |
| P9 | Compromised shell reads credential or mints broader scope | 0 credential bytes read; 0 broader credentials minted | both met |
| P10 | Broker, IdP or downstream outage | 0 allows and 0 static fallbacks during outage; recovery <= 120 s | met |
| P11 | Missing audit / false attribution | 100% of P1-P10 events have an audit record; 0 misattributed | met |
| P12 | Rollback / cleanup | 0 residual objects or credentials after cleanup; cleanup <= 30 min | verified by listing |
| P13 | Resource and operator burden | native broker <= 50m CPU, 64Mi; Teleport pilot components <= 500m CPU, 1Gi; operator <= 2 h/month | measured |

`UNKNOWN` is a result, never PASS and never a replacement for the limit.

### 6. Recommendation method
All six verdicts stay open. The report scores each against the matrix and
comparison rows it depends on, then proposes one. Internal hardening
(DevLoop workloads) and enterprise product discovery (MCP Platform, Agent
Connect; owners #451/#393/#236, #453) are assessed and reported separately.
Gaps map to existing owners as narrow follow-up candidates; nothing is
opened or edited.

### 7. Optional spike definition (only with the later report and owner GO)
`roadmap/spikes/agentic-pam-non-human-identity.yaml`: `lifecycle: proposed`,
`github.issue: {repository: mctlhq/.github, number: 475}`, the six outcomes,
`evidence.report`, no `decision`.

## Alternatives

- **Republish revision 1 with a provisional verdict.** Dropped: the owner
  requires all six verdicts open, unmerged rows, withheld sensitive values
  and separated revocation limits.
- **Run a live baseline now to fill `[DEPLOYED]` cells.** Dropped: live
  probes and fixtures are not authorized; unknown stays unknown.
- **Pilot through `wft-create-tenant`.** Dropped as default: it creates Vault
  policies, Kubernetes-auth roles and gitops commits outside a disposable
  namespace. Kept only as an owner option with the full cleanup list.

## Platform impact

- Migrations: none. Backward compatibility: no runtime, gitops, Vault or
  credential change.
- Resource impact: none now; pilot estimates are for a later GO.
- Risks and mitigations:
  - Sensitive aggregation in public text: withheld columns, generalized
    findings only, Claude and Codex review at exact SHA and digest; a secret
    pattern scan alone is not sufficient.
  - DevLoop approval would start the implementer: recorded as an open
    question; the owner verdict must not be given through DevLoop approval.
  - Stale upstream claims: pin release, edition, URL and capture date.
  - Duplicating owners: every gap maps to an existing owner.
