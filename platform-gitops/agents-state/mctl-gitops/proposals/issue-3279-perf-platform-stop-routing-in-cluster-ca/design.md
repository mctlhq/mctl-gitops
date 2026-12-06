# Design: issue-3279-perf-platform-stop-routing-in-cluster-ca

## Current state

### The edge constraint

Every platform hostname is published through Cloudflare -> Hetzner LB ->
Traefik. Traefik's `TLSOption default` (namespace `traefik`,
`RequireAndVerifyClientCert` against the origin-pull CA) applies to every
router, so an in-cluster client cannot talk to Traefik directly over TLS on
those hosts. In-cluster callers therefore have exactly two working paths: the
public hostname through Cloudflare, or the Kubernetes Service.

### Precedent already in the repo (internal path works today)

- `platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml`:
  `VAULT_ADDR: http://vault-active.vault.svc.cluster.local:8200`, with a
  comment recording the 2026-10-09 outage where `/readyz` timed out through
  `https://secrets.mctl.ai` for five hours. Admitted by
  `bootstrap/templates/core-infra/vault-netpol.yaml` (`allow-vault-ingress`,
  rule for namespace `mctl-api` + pod `app.kubernetes.io/name: mctl-api`).
- `platform-gitops/services/labs/argocd-mcp/values.yaml`:
  `ARGOCD_BASE_URL: http://argocd-server.argocd.svc.cluster.local`, admitted by
  `allow-argocd-mcp-to-server` in `platform-gitops/argocd/templates/networkpolicy.yaml`
  (namespaceSelector `labs` AND podSelector `instance: labs-argocd-mcp`, port
  8080). argocd-server runs `server.insecure: true` (`argocd/values.yaml`).
- `platform-gitops/argo-workflows/config/mctl-platform-config.yaml`:
  `MCTL_API_URL: "http://mctl-api.mctl-api.svc.cluster.local:8080"`, used by
  `wft-add-custom-domain.yaml`; `cwft-global-workflow-completion-hook.yaml` and
  `wft-delete-tenant-safe.yaml` call the same Service.
- `bootstrap/templates/mctl-platform/mctl-agent.yaml`:
  `MCTL_API_URL: "http://mctl-api.mctl-api.svc:8080"`; `mctl-glovo.yaml`:
  `GLOVO_CONSENT_API_URL: "http://mctl-api.mctl-api.svc:8080"`.
- `services/labs/agent-worker-*/values.yaml`: `AGENT_API_BASE_URL` points at
  `labs-mctl-telegram[-preview]-base-service[.labs.svc]:8080`;
  `services/labs/pa-server/values.yaml` notes the worker reaches `/api/pa/v1/*`
  over the cluster Service.
- `docs/runbooks/mctl-agents-egress.md`: agent step pods already carry
  `mctl-api.mctl-api` in `NO_PROXY`, and list `api.mctl.ai:443` as a proxied
  host used by implement, investigate, run, usage-collector and shepherd.

### In-cluster callers of public hostnames found in gitops (grep over `platform-gitops/`)

| Caller (file) | Variable / call | Host | Nature |
|---|---|---|---|
| mctl-api (`bootstrap/templates/mctl-platform/mctl-api.yaml`) | `ARGOCD_URL: https://ops.mctl.ai` | ops | transport (Argo CD API) |
| mctl-api | `SELF_URL: https://api.mctl.ai` | api | identity/self links (stays public) |
| CWFTs `cwft-mctl-agents-{implement,investigate,run,shepherd}.yaml` | `curl -X POST "https://api.mctl.ai/api/v1/incidents"` and `/incidents/resolve-by-fingerprint` (hard-coded) | api | transport (likely the `curl` UA) |
| `cwft-mctl-agents-usage-collector.yaml` | `MCTL_API_BASE_URL: https://api.mctl.ai` | api | transport (Python) |
| shepherd / `wft-lifecycle-bootstrap.yaml` | `MCTL_API_BASE_URL` deliberately unset; default lives in mctl-agents `orchestrator/temporal/mctl_client.py` | api | transport, code default (Python) |
| mctl-portal / Backstage (`mctl-portal.yaml`) | `VAULT_ADDR: "https://secrets.mctl.ai"` (ExternalSecret template) | secrets | transport (likely the `secrets.mctl.ai node` UA) |
| mctl-portal (`mctl-portal.yaml` ~L606) | `workItems.baseUrl: https://api.mctl.ai` | api | transport |
| `services/admins/mctl-support/values.yaml` | `MCTL_API_URL: https://api.mctl.ai`; `MCTL_AUTH_ISSUER: https://api.mctl.ai` | api | transport + issuer (issuer stays public) |
| `services/labs/coolify-mcp/values.yaml` | `VAULT_ADDR: https://secrets.mctl.ai` | secrets | transport |
| `services/labs/mctl-telegram{,-preview}/values.yaml` | `workContext.apiBaseUrl: ""` (falls back to mctl-telegram's own default) | api | transport, code default (Go) |
| mctl-telegram, mctl-telegram-preview, pa-server | `PA_SERVER_ALICE_{ISSUER,AUTHORIZATION_ENDPOINT,TOKEN_ENDPOINT,REVOCATION_ENDPOINT,RESOURCE}` and `PA_SERVER_TG_*` | alice, tg, tg-preview | OAuth identity (stay public) |
| same | `PA_SERVER_ALICE_MCP_URL`, `PA_SERVER_TG_MCP_URL` | alice, tg, tg-preview | MCP transport, OAuth-protected (likely the Go UA on alice/tg/tg-preview) |
| `services/labs/claude-remote/values.yaml` | `MCTL_EVENTS_TELEGRAM_MCP_URL: "https://tg-preview.mctl.ai/mcp"` | tg-preview | MCP transport |
| Argo CD, Argo Workflows, Forgejo, Grafana, mctl-glovo, mctl-api, zitadel-iac | issuer / discovery / JWKS / token on auth.mctl.ai | auth | OIDC, out of scope (#3282) |
| blackbox `vmprobes.yaml`, access-login probe, mctl-telegram canary (`values.yaml` ~L1104) | public probes | all | intentional, out of scope (#3280) |

Not found in gitops values (from code defaults or runtime config): the
`tg.mctl.ai node` caller, the `ChatGPT-User/Perplexity-User/Claude-User` UAs
on tg.mctl.ai, and `api.mctl.ai claude-code` (agent SDK MCP connection).

### NetworkPolicy reach of the targets today

- `mctl-api` (`bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`):
  admits same namespace, traefik, kube-system, monitoring, argo-workflows,
  mctl-glovo server and the whole `admins` namespace. **Not** `labs`, **not**
  `backstage`.
- `vault` (`vault-netpol.yaml`): admits traefik, ESO controller, mctl-api,
  mctl-glovo server, labs-mctl-telegram, labs-pa-server, argo-workflows,
  vault-human-auth-iac and tenant workflow pods. **Not** backstage, **not**
  labs-coolify-mcp.
- `argocd` (`argocd/templates/networkpolicy.yaml`): default-deny; argocd-server
  admits traefik and labs-argocd-mcp only. **Not** mctl-api.
- `labs` tenant: same-namespace traffic and `allowClusterEgress: true`
  (`tenants/labs/values.yaml`), so labs -> labs calls need no new rule.

Deployed state checked:
- `mctl_list_services(team=labs)`: complete=true, 27 services, all Synced;
  confirms mctl-telegram (hosts tg.mctl.ai, labs-mctl-telegram.mctl.ai),
  mctl-telegram-preview (tg-preview.mctl.ai), mctl-alice (alice.mctl.ai, port
  8080), pa-server (no host), claude-remote, coolify-mcp (coolify.mctl.ai),
  argocd-mcp, agent-worker-* exist in `labs`.
- `mctl_get_service_config(admins, mctl-support)`: image 0.4.1, host
  support.mctl.ai, port 8080, base-service.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-support/values.yaml`: same
  `MCTL_API_URL`/`MCTL_AUTH_ISSUER` lines as the clone.
- Not checked live: the env actually running in the mctl-api, mctl-portal and
  CWFT pods (no read tool for platform-namespace pod env in this run); Service
  names/ports for `vault-active`, `argocd-server`, `mctl-api` are taken from
  existing in-repo callers, not from a live Service read. Source code defaults
  in mctl-telegram, mctl-agents, mctl-api were not read (other repos). These
  gaps are carried in Open questions and in task 1.

## Proposed solution

### 1. Convention (documented once, applied per service)

New runbook `docs/runbooks/in-cluster-service-discovery.md`:

- An in-cluster caller reaches a platform service through its Service:
  `http://<svc>.<ns>.svc.cluster.local[:port]`. The value lives in gitops
  values (service `values.yaml`, bootstrap template, CWFT env or the
  `mctl-platform-config` ConfigMap). It is never hard-coded in application
  code and never computed from the public URL.
- If a variable is only a transport base URL (for example `VAULT_ADDR`,
  `MCTL_API_BASE_URL`), its value is repointed in place, as mctl-api's
  `VAULT_ADDR` already is, and a comment marks it internal.
- If the application uses one URL for both identity (issuer, audience,
  resource, redirect URI, user-facing links) and transport, the public URL
  stays and a sibling `<DEP>_INTERNAL_URL` carries the internal address. This
  needs application support and is done in that repo.
- Every new path gets a NetworkPolicy ingress rule on the target namespace:
  namespaceSelector AND podSelector in one element, the target port only
  (pattern of `allow-argocd-mcp-to-server`). Service authentication is
  unchanged.
- Agent step pods that go through the egress proxy need the target in
  `NO_PROXY` (`mctl-api.mctl-api` already is).
- Each migrated service's values carry a short comment block listing which of
  its URL variables are internal and which are public, and why.

### 2. Inventory / allowlist (superseded by the amendment: see below)

**Amended 2026-12-06.** The separate `in-cluster-edge-calls.yaml` and its
test below are dropped, because #3284 owns the one machine-readable list
(`public-endpoint-dependencies.yaml`, with classes, owners and
`pending-migration` entries tracked by #3279). This proposal keeps the
human table in the runbook (task 1), with the classes from the amendment,
and removes allowlist entries as callers migrate. The original text stays
for context:

New file `platform-gitops/governance/in-cluster-edge-calls.yaml`, following
the shape of the existing `governance/*.yaml` inventories
(`control-plane-failure-paths.yaml`: schema id, closed sets, a pytest
validator wired into `validate-manifests.yml`):

```yaml
schema: mctl-in-cluster-edge-calls/v1
measured: {source: cloudflare-graphql httpRequestsAdaptiveGroups, window: 2026-11-29/2026-12-05}
calls:
  - id: mctl-api-argocd
    host: ops.mctl.ai
    user_agent: Go-http-client/2.0
    workload: mctl-api/mctl-api
    variables: [ARGOCD_URL]
    decision: internal        # internal | public
    status: done              # planned | blocked | done
    internal_url: http://argocd-server.argocd.svc.cluster.local
    tracked_by: mctlhq/mctl-gitops#3279
    requests_7d_before: 80500
    requests_7d_after: null
  - id: mctl-support-issuer
    host: api.mctl.ai
    workload: admins/mctl-support
    variables: [MCTL_AUTH_ISSUER]
    decision: public
    reason: OAuth issuer must equal the public issuer string
```

Test `tests/test_in_cluster_edge_calls.py`: schema, closed sets, `reason`
required for `public`, `tracked_by` required unless `status: done`, unique
ids, and a cross-check that every `https://(ops|api|tg|tg-preview|secrets|alice)\.mctl\.ai`
URL in a value position under `platform-gitops/` (excluding probes, catalog
info, backstage templates, zitadel-iac redirect URIs and comments) is covered
by some entry. #3284 later turns the same file into its enforced allowlist.

### 3. Gitops migrations (this repo, each its own PR)

| PR | Change | NetworkPolicy |
|---|---|---|
| A | CWFTs implement/investigate/run/shepherd: replace hard-coded `https://api.mctl.ai/api/v1/incidents...` with `${MCTL_API_URL}` from `mctl-platform-config` (env `valueFrom.configMapKeyRef`). An empty value fails the exit-handler step visibly; it never falls back to the public URL. The usage collector (M4) is code-first: `usage_ledger.py` refuses non-https with a token | none (argo-workflows already admitted; `NO_PROXY` already has it) |
| B | **Blocked on the owner's transport decision for Argo CD (§6).** mctl-api `ARGOCD_URL` -> `http://argocd-server.argocd.svc.cluster.local` (only if mctl-api uses it as API base only; otherwise mctl-api adds `ARGOCD_INTERNAL_URL`, see section 4) | `allow-mctl-api-to-argocd-server` in `argocd/templates/networkpolicy.yaml`: ns `mctl-api` AND pod `app.kubernetes.io/name: mctl-api`, port 8080 |
| C | Split. **C1:** `workItems.baseUrl` and `customDomains.baseUrl` -> `http://mctl-api.mctl-api.svc.cluster.local:8080`. **C2, blocked on the owner's Vault decision (§6):** mctl-portal `VAULT_ADDR` -> `http://vault-active.vault.svc.cluster.local:8200` | vault-netpol: backstage pod rule, port 8200; mctl-api-netpol: backstage pod rule, port 8080 |
| D | **Blocked on the owner's Vault decision (§6).** coolify-mcp `VAULT_ADDR` -> internal | vault-netpol: labs AND `instance: labs-coolify-mcp`, port 8200 |
| E | mctl-support `MCTL_API_URL` -> internal (admins already admitted); `MCTL_AUTH_ISSUER` stays public | none |
| F | mctl-telegram / -preview `workContext.apiBaseUrl` -> internal | mctl-api-netpol: labs AND `instance in (labs-mctl-telegram, labs-mctl-telegram-preview, labs-pa-server)`, port 8080 |
| G1 | **Blocked on the owner's transport decision for tg (§6).** mctl-getmatch `TG_MCP_URL` -> `http://labs-mctl-telegram-base-service.labs.svc.cluster.local:8080/mcp`, only if the tg MCP server does not bind requests to the public Host or OAuth `resource` | none for the path (labs -> labs is same namespace); if the tg Service gains an ingress policy later, it must admit `instance: labs-mctl-getmatch` on 8080 |
| G | PA and claude-remote MCP transport to tg/tg-preview/alice: `PA_SERVER_ALICE_MCP_INTERNAL_URL`, `PA_SERVER_TG_MCP_INTERNAL_URL`, claude-remote telegram MCP internal URL, set to `http://labs-mctl-alice-base-service.labs.svc.cluster.local:8080/mcp` etc. Only after the mctl-telegram / claude-remote code reads them | none (labs -> labs) |

The exact Service name of each base-service release is taken from the
rendered chart (`helm template`) in the PR, not assumed. Portal's Vault
client must still authenticate (its existing token/Kubernetes auth is
unchanged by switching the address).

### 4. Cross-repo follow-ups (one issue/PR per repo, listed in the inventory)

- mctl-agents: `orchestrator/temporal/mctl_client.py` default and the worker
  `values.yaml` (`services/admins/mctl-agents-worker*`) -> read
  `MCTL_API_BASE_URL` from values, set to internal in gitops (python-httpx and
  Python-urllib UAs).
- mctl-api: confirm `ARGOCD_URL` semantics; add `ARGOCD_INTERNAL_URL` if it
  builds links. `SELF_URL` stays public.
- mctl-telegram: `*_MCP_INTERNAL_URL` support for the PA clients, keeping
  issuer/resource/audience public; `MCTL_API_BASE_URL` default.
- claude-remote: internal telegram MCP URL.
- Unidentified callers (tg node, tg AI-user UAs, api claude-code): identify
  first; the AI-user UAs on tg.mctl.ai may be external fetches proxied
  through a cluster workload, in which case they stay public with a reason.

### 5. Verification

After each rollout, re-run the same Cloudflare query filtered to cluster
egress and the host/UA, record before/after in the inventory entry, and set
`status: done` only when the count dropped to probe-only levels.

### 6. Threat model for plaintext in-cluster transport (owner decision 2026-12-06)

**Assets.** Bearer tokens sent to mctl-api:
- the mctl-agents service token;
- mctl-support's token;
- the work-context tokens of mctl-telegram;
- Backstage's surface token.

The request and response bodies (incidents, work items) are assets as well.

**Today's public path** is pod -> TLS to the Cloudflare edge (Cloudflare
decrypts) -> origin mTLS -> Hetzner LB -> Traefik (TLS ends here) -> **plain
HTTP** to the backend Service over the pod network. So the same tokens
already cross flannel vxlan unencrypted on the last hop. The direct path moves
the plaintext segment's start from the Traefik node to the caller's node. It
does not add a new class of exposure. Task 1 verifies the last hop for each
target backend.

**Adversaries and what plaintext gives them:**
- **Root on a node.** It can already read every Secret mounted on that node
  and the memory of its pods, including the target's if the target runs there.
  The only extra it gains is tokens from callers on other nodes heading to a
  pod on its node, which it already sees today on the Traefik -> backend hop.
- **An observer of the Hetzner private network.** It already sees the
  Traefik -> backend hop today. Cloudflare already sees plaintext on the
  public path.
- **A pod that can sniff the node's network.** It needs `hostNetwork` or a
  host-level capability. Precondition: tenant namespaces run PSA `baseline`
  or stricter, which forbids `hostNetwork`. Task 1 lists every namespace
  that is allowed it, and each is platform-owned.
- **A pod that can connect to the Service.** The NetworkPolicy admits only
  the named caller (namespaceSelector AND podSelector, one port), and the
  bearer auth is unchanged (T2, T3).

**Preconditions (T5), verified before the first plaintext PR:**
- Traefik -> backend is plain HTTP for the target;
- no `hostNetwork` in tenant namespaces;
- a narrow NetworkPolicy per path;
- service auth unchanged;
- no TLS skip-verify anywhere.

**Decision.** The owner accepted plaintext for mctl-api-bound rows under these
preconditions on 2026-12-06.

**Not covered.** The decision covers only rows whose target is the
mctl-api Service. Every other credential-bearing target waits for a
separate owner decision on #3279: either this threat model, or the
internal TLS pattern from #3282 (a cert-manager CA and a TLS-only
ClusterIP endpoint). Today that means:
- Vault (M13, M14): the replies carry secret values;
- the Argo CD API (M1): mctl-api's Argo CD token;
- mctl-support's A2A endpoint (M11);
- the tg and alice MCP and OAuth endpoints (M18-M22): OAuth access and
  refresh tokens.
A row found later with a non-mctl-api target joins this list.

### 7. Per-caller contract (every migration PR)

Each PR body carries:

1. **Evidence.** Config `path:line` and the client code `path:line`, both at a
   pinned SHA. The code shows which URL the client uses and that it does not
   retry another base URL.
2. **Edge controls.** The task 1 line for the target host, with how each
   control is preserved.
3. **Transport.** The owner decision it relies on (§6), and the T5
   preconditions for that target.
4. **Negative tests.**
   - T2: NetworkPolicy both ways.
   - T3: 401 without a token or with an invalid token; 403 for another
     tenant or principal where scoped; the same codes as on the public path.
5. **No fallback (T4).** A failing internal path makes the caller fail
   visibly, and no request goes to the public host.
6. **Rollback.** The exact revert, and caller-side proof that it took: the public URL is back in the config, one real operation succeeds, and it shows up on the public host.
7. **Allowlist.** It removes its `pending-migration` entry from #3284's file,
   if that file exists, and updates the runbook line.

## Alternatives

1. **Cluster-wide DNS override of `*.mctl.ai` to Traefik (CoreDNS rewrite).**
   Rejected: `TLSOption default` requires the origin-pull client cert, so
   every in-cluster TLS handshake would fail; loosening it is explicitly
   forbidden by the issue.
2. **A separate ClusterIP-only Traefik entrypoint without client-cert
   enforcement, limited by NetworkPolicy.** Kept as a fallback only: it adds a
   second ingress surface and router duplication for every host, and the
   direct-Service path already works for every caller found. Would only be
   reconsidered for a caller that genuinely needs Traefik middleware on the
   internal path; then ClusterIP only, no LB/hostPort, NetworkPolicy-limited.
3. **Derive the internal URL from the public one in code (host -> Service
   map).** Rejected by the issue's convention: it couples application code to
   cluster topology and breaks silently when a Service is renamed.
4. **Upgrade Cloudflare plan / Argo Smart Routing.** Does not remove the
   dependency and is the subject of the wider epic, not this issue.

## Platform impact

- **Migrations:** none of data. Each PR changes env values and adds one
  NetworkPolicy rule; pods roll on the env change (mctl-api needs its
  `ROLLOUT_MARKER` bump, per the comment in `mctl-api.yaml`).
- **Backward compatibility:** public hostnames, issuers, audiences, redirect
  URIs and edge config are untouched; external users see no change.
- **Resource impact:** removes ~200k requests/week from the edge; negligible
  in-cluster load change (same requests, shorter path).
- **Risks and mitigations:**
  - A missing NetworkPolicy rule makes the new path fail closed (connection
    timeout). Mitigation: the rule lands in the same PR as the URL change,
    and the PR test plan calls the endpoint from the pod after sync.
  - Plain HTTP inside the cluster: bearer tokens cross the pod network
    unencrypted. Precedent alone is not enough under the amendment. The
    threat model and the owner's decision are in §6. They cover
    mctl-api-bound rows; Vault and Argo CD rows wait for their own decision.
  - A caller silently falling back to the public host would hide internal
    failures and keep the edge dependency. T4 checks each caller, and the
    code-first issues ask for fail-closed behaviour.
  - An edge control lost on the direct path (Access, rate limit, Host-based
    tenant routing). Task 1 lists the controls per host, and any loss blocks
    the row.
  - Services that validate Host/resource reject internal calls. Mitigation:
    those (PR G) are gated on code support and stay `blocked`.
  - Losing the public path as an implicit health signal: covered by the
    blackbox probes, which are explicitly kept (#3280).
  - mctl-api `/readyz` depends on Argo CD reachability? If so, PR B changes a
    readiness dependency; verify on rollout, rollback is a one-line revert.
