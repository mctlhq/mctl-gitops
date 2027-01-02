# In-cluster service discovery

Tracker: mctl-gitops#3279, part of the Edge Independence epic
(mctlhq/.github#462) and ADR 0005 (`docs/adr/0005-edge-independence.md`).

A workload in this cluster that calls another workload in this cluster uses
the target's Kubernetes Service, not its public `*.mctl.ai` hostname. The
public path is pod -> Cloudflare edge -> Hetzner LB -> Traefik -> pod. During
Cloudflare Traffic Manager steering (#3144) it adds seconds per request, and
it fails with the edge.

This runbook is the human record of the audit (tasks 1 to 3 of the #3279
proposal): the convention, the threat model and the owner's decision, the
contract every migration PR follows, the edge controls of each target host,
and one line per caller with its class and verdict. Migrations themselves
are separate issues and PRs, one per caller group.

Evidence is pinned as `path:line@sha`. Paths without a repository prefix are
in mctl-gitops at `e69677c28`. Other repositories are named in front of the
path, at the default-branch commit read on 2026-12-06:

| repository | commit |
| --- | --- |
| mctl-api | `654514096` |
| mctl-agents | `f7df0f8d8` |
| mctl-telegram | `51d980908` |
| mctl-support | `f16c86589` |
| mctl-portal | `504adbf87` |
| mctl-glovo | `11fed9a88` |
| mctl-getmatch | `eaf8618f6` |
| mctl-coolify-mcp | `d32af522a` |

## 1. Convention

- An in-cluster caller reaches a platform service at
  `http://<svc>.<ns>.svc.cluster.local[:port]`. The value lives in gitops
  (a service `values.yaml`, a bootstrap template, CWFT env or the
  `mctl-platform-config` ConfigMap). It is never hard-coded in application
  code and never computed from the public URL.
- If a variable is only a transport base URL (`VAULT_ADDR`,
  `MCTL_API_BASE_URL`, `MCTL_API_URL`), its value is repointed in place, as
  mctl-api's `VAULT_ADDR` already is, and a comment marks it internal.
- If the application uses one URL both as an identifier (issuer, audience,
  resource, redirect URI, user-facing link) and for transport, the public URL
  stays and a sibling `<DEP>_INTERNAL_URL` carries the internal address. That
  needs application support and is done in the application's repository
  first.
- Every new path gets a NetworkPolicy ingress rule on the target namespace:
  `namespaceSelector` AND `podSelector` in one `from` element, and the target
  port only (pattern: `allow-argocd-mcp-to-server` in
  `platform-gitops/argocd/templates/networkpolicy.yaml`). A
  `namespaceSelector` alone also matches hostNetwork pods (#1818). Service
  authentication is unchanged.
- Agent step pods behind the egress proxy need the target in `NO_PROXY`.
  The agent templates already carry `.svc.cluster.local`.
- Each migrated service's values carry a short comment saying which of its
  URL variables are internal, which are public, and why.
- A caller never falls back to the public URL when the internal one fails.
  Where a client's code default is a public URL, the gitops value must be
  set explicitly, and the code default is tracked as a follow-up to fail
  closed.

## 2. Threat model for plaintext in-cluster transport

**Assets.** Bearer tokens sent to mctl-api:
- the mctl-agents service token;
- mctl-support's token, and the user tokens it relays to mctl-api's MCP endpoint;
- mctl-telegram's work-context token;
- Backstage's surface token.

The request and response bodies (incidents, work items) are assets as well.

**Today's public path.** The pod opens TLS to the Cloudflare edge, where
Cloudflare decrypts. The edge connects to the origin with mTLS through the
Hetzner LB. Traefik ends TLS. From Traefik to the backend Service the request
travels as plain HTTP on the pod network. The same tokens therefore already
cross the pod network unencrypted on the last hop. A direct call moves the
start of the plaintext segment from the Traefik node to the caller's node.
It adds no new class of exposure.

**Adversaries:**
- **Root on a node** already reads every Secret mounted there and the memory
  of its pods. The only extra it gains is tokens from callers on other nodes
  heading to a pod on its node. It sees those today on the Traefik-to-backend
  hop.
- **An observer of the Hetzner private network** sees the Traefik-to-backend
  hop today. Cloudflare sees plaintext on the public path.
- **A pod that can sniff the node network** needs `hostNetwork` or a
  host-level capability (see the preconditions below).
- **A pod that can connect to the Service** must pass a NetworkPolicy that
  names the caller pod and one port. Bearer authentication is unchanged.

**Owner decision (2026-12-06, recorded on #3279).** Plaintext is accepted for
rows whose target is the **mctl-api Service**, under the preconditions below.

**Not covered.** Every other credential-bearing target waits for a separate
owner decision on #3279: either this threat model, or the internal TLS
pattern of #3282 (a cert-manager CA and a TLS-only ClusterIP endpoint).
Today that is:
- Vault (M13, M14);
- mctl-support's A2A endpoint (M11);
- the Argo Workflows server (M17);
- the tg and alice MCP and OAuth endpoints (M18 to M22).

M1 (the Argo CD API) left this list on 2026-12-11. The owner chose
authenticated internal TLS. The design is
`docs/runbooks/argocd-internal-api.md`. It does not migrate the caller:
`ARGOCD_URL` stays `https://ops.mctl.ai` until a later proposal and GO.
Plaintext on `argocd-server:80` is not that decision.

A row found later with a non-mctl-api target joins this list.

### Preconditions, checked 2026-12-06 (read-only)

| precondition | result |
| --- | --- |
| Traefik reaches the target backend over plain HTTP | **Holds for mctl-api**: Service `mctl-api` port `http` 8080, no `serversscheme` annotation, so Traefik speaks HTTP to it. The same holds for argocd-server (80 -> 8080, `server.insecure`), `vault-active` (8200) and the `support`, `tg`, `tg-preview` and `alice` base-service Services (8080). It does **not** hold for `argo-workflows-server`: Traefik reaches it over TLS (`traefik.ingress.kubernetes.io/service.serversscheme: https` and a serversTransport). A plaintext M17 would therefore be a downgrade. |
| No `hostNetwork` pods in tenant namespaces | **Holds.** Every tenant namespace enforces PSA `restricted` (`admins`, `admins-preview`, one external tenant and its preview, `labs`, `labs-preview`, `mctl`, `mctl-preview`, `mctl-glovo`, `redloop`) or `baseline` (`commerce-proof`, `connect-rehearsal`, a second external tenant, and their previews). Both forbid `hostNetwork`. Namespaces that may run `hostNetwork` pods are all platform-owned: `system-upgrade` (PSA `privileged`) and the 27 namespaces without a PSA label: `argo-rollouts`, `argo-workflows`, `argocd`, `backstage`, `cert-manager`, `cnpg-system`, `database`, `default`, `external-secrets`, `forgejo`, `grafana-iac`, `kube-node-lease`, `kube-public`, `kube-system`, `local-path-storage`, `mctl-agents-egress`, `mctl-api`, `monitoring`, `platform-db`, `platform-events`, `reflector-system`, `temporal`, `tracing`, `traefik`, `vault`, `vault-human-auth-iac`, `zitadel`. Pods that run with `hostNetwork` today are in `monitoring` (node-exporter DaemonSet) and `kube-system` (cloud controller, k3s helm-install Jobs). Observation, not a blocker: an unlabeled namespace admits any pod spec. In `argo-workflows`, who may create such pods is governed by RBAC and by which templates a workflow may reference (see the CVE note in `bootstrap/templates/core-infra/argo-workflows.yaml`). |
| A narrow NetworkPolicy per path | Required in every migration PR (section 3). The existing `allow-mctl-api-ingress` admits whole namespaces (`argo-workflows`, `admins`) on all ports. New rules must not copy that shape. |
| Service authentication unchanged | No migration changes a token, a scope or an mctl-api route. mctl-api derives tenant and principal from the bearer token. The request `Host` is read only by the `/docs` redirect (mctl-api `internal/api/router.go:631@654514096`). |
| No TLS skip-verify | **Holds for the callers of the migrating rows.** No `InsecureSkipVerify`, `verify=False`, `NODE_TLS_REJECT_UNAUTHORIZED` or `rejectUnauthorized: false` in mctl-telegram `internal/workctx`, mctl-support `src`, mctl-portal `plugins` or mctl-agents `orchestrator`. No `curl -k` in the agent CWFTs. |

## 3. Per-caller contract (every migration PR)

Each migration PR body carries:

1. **Evidence.** The config line and the client code line, both pinned to a
   commit. The code shows which URL the client uses and that it does not
   retry another base URL.
2. **Edge controls.** The section 4 line for the target host, and how each
   control is kept.
3. **Transport.** The owner decision it relies on (section 2) and the
   preconditions for that target.
4. **Negative tests.**
   - T2: the NetworkPolicy both ways. The named caller connects, and a pod
     that is not named does not.
   - T3: 401 without a token or with an invalid one, and 403 where the route
     is scoped to another tenant or principal. The codes must be the same as
     on the public path.
5. **No fallback (T4).** A failing internal path makes the caller fail
   visibly. No request goes to the public host.
6. **Rollback.** The exact revert, and proof on the caller's side that it
   took effect:
   - the public URL is back in the config;
   - one real operation succeeds;
   - that operation shows up on the public host.
7. **Allowlist.** The PR removes its `pending-migration` entry from #3284's
   `platform-gitops/governance/public-endpoint-dependencies.yaml` and updates
   its line in section 5.

Runtime checks the implementer cannot run go into a "Post-merge
verification" section, run by the lead:
- live T2 and T3;
- the Cloudflare count for the host, user agent and path from cluster egress
  over 24 hours after the rollout.

## 4. Edge controls of the target hosts

What the public path enforces today, and how a direct Service call keeps it.
The answer for each control is one of three: also enforced by the service;
not applicable, with evidence; or a blocker.

### Zone-wide (Cloudflare zone mctl.ai, Free plan, read 2026-12-06)

| control | answer |
| --- | --- |
| Cloudflare Access applications | **Not applicable** to the target hosts. The account's Access applications (read live; defined under `infrastructure/cloudflare/account/`) cover `argocd`, `mcp`, `projects`, `events-valkey`, `media`, `jellyfin` and `access-zitadel-test`. None of them is a host below. |
| Custom rule `seerr`: skip SBFM and BIC for AS24940 on the listed hosts (`infrastructure/cloudflare/zones/mctl-ai/firewall.tf:25`) | **Not applicable.** It is an exemption that lets cluster calls through, not a control on them. It lists `secrets`, `ops`, `app`, `api`, `media`, `tg`, `tg-preview` and `workflows`. It does not list `alice`, `auth` or `support`. On `auth`, most cluster OIDC fetches get the bot action `link_maze_injected` today (#3279 dynamic half, #3282). |
| Custom rules `block_archive_probes_apex`, `block_spoofed_crawlers`, `block_staging_redloop_emergency` | **Not applicable.** They cover the apex host, unverified crawler user agents and a staging host. |
| Rate limiting | **Not applicable.** No rate-limiting rule is deployed (the zone has no `http_ratelimit` entrypoint). |
| Cloudflare Managed Free Ruleset, DDoS L7, Browser Integrity Check | **Not applicable to an authenticated platform caller.** These target anonymous internet traffic. On the direct path, only the caller pod named in the NetworkPolicy reaches the Service. |

### Traefik (all hosts)

| control | answer |
| --- | --- |
| Entrypoint `websecure` middleware `traefik-cloudflare-origin` (ipAllowList of Cloudflare ranges) and `TLSOption default` (origin-pull mTLS) | **Not applicable.** They decide who may reach Traefik. On the direct path the NetworkPolicy decides who may reach the Service. |
| Per-router middlewares | None on the target hosts' Ingresses, except the IngressRoutes on `tg` and `tg-preview`. Those deny `/metrics` at the edge, and route `/pa/` on `tg` to pa-server (see below). |

### Per target host

| host (Service) | rows | host-specific controls and answers |
| --- | --- | --- |
| `api.mctl.ai` (`mctl-api.mctl-api:8080`) | M2-M10, M12, M15, M16 | **Path allowlist on the Ingress:** 13 prefixes are published, and the Service serves every route. The only extra root route is `/metrics`, which mctl-api serves only to requests without forwarded headers (`clusterOnly`, `internal/api/security.go:44@654514096`). Answer: **not a blocker**. It exposes telemetry only, and `argo-workflows`, `admins` and `monitoring` already reach it. Each PR names it. **Sticky cookie** on the Service (`mctl_api_affinity`): **not applicable**. It serves the browser identity-link flow (`bootstrap/templates/mctl-platform/mctl-api.yaml:26-30,37-41`), and MCP is stateless (`internal/mcp/server.go:259@654514096`). **Host-based routing or tenant derivation:** the only dispatch by `Host` is the reserved Connect host (`internal/api/connect_host.go:110@654514096`). Any other `Host`, the Service name included, gets the router that serves `api.mctl.ai`. The tenant and principal come from the token, so this is **also enforced by the service**. **Rate limits:** the authenticated `/api/v1` and `/mcp` group limits per user or principal (`internal/api/router.go:785,802,852@654514096`), not per IP, so they are **also enforced by the service**. The per-IP limits on the unauthenticated OAuth routes are not used by these callers. `X-Forwarded-For` is trusted only from the Traefik pods (`TRUSTED_PROXY_CIDRS`, `bootstrap/templates/mctl-platform/mctl-api.yaml:514`), so a direct caller cannot spoof its client IP. |
| `ops.mctl.ai` (`argocd-server.argocd:80`) | M1 | Argo CD RBAC on mctl-api's Argo CD token: **also enforced by the service**. Network: argocd-server admits only the Traefik pods and `labs-argocd-mcp`, on port 8080, today. Transport decided 2026-12-11: authenticated internal TLS (`docs/runbooks/argocd-internal-api.md`). Not migrated. The public host, Ingress and NetworkPolicy stay until a later GO. |
| `support.mctl.ai` (`admins-mctl-support-base-service.admins:8080`) | M11 | Not in the AS skip rule. Token audience `https://support.mctl.ai` (mctl-support `src/mctl_support/config.py:37@f16c86589`): **also enforced by the service**. Blocked on owner decision and code-first. |
| `secrets.mctl.ai` (`vault-active.vault:8200`) | M13, M14 | Vault token and policy: **also enforced by the service**. Replies carry secret values. Blocked on the owner's transport decision. |
| `workflows.mctl.ai` (`argo-workflows-server.argo-workflows:2746`) | M17 | **Blocker for plaintext:** Traefik reaches this backend over TLS today. Needs internal TLS or an owner decision. |
| `tg.mctl.ai` (`labs-mctl-telegram-base-service.labs:8080`) | M18, M19 | `/metrics` is denied at the edge but served on the Service. `/pa/` on this host is routed to pa-server, which is host-plus-path routing. Whether MCP and worker-token calls accept an internal `Host` is not established (U5 of the static inventory). That is a **blocker** until verified. Blocked on owner decision. |
| `tg-preview.mctl.ai` (`labs-mctl-telegram-preview-base-service.labs:8080`) | M21 | As `tg.mctl.ai`. Blocked on owner decision and code-first. |
| `alice.mctl.ai` (`labs-mctl-alice-base-service.labs:8080`) | M20, M22 | Not in the AS skip rule. MCP OAuth audience: verify as U5. Blocked on owner decision and code-first. |

## 5. Callers (task 1)

Classes:
- `runtime-request`: a server-side call that migrates;
- `identifier`: issuer, audience or resource;
- `link-generation`;
- `outside-in-probe`;
- `external-client`: the caller is not a cluster workload.

Only `runtime-request` rows migrate. Identifiers, links, probes and external
callers are listed in the static inventory on #3279, and #3284's allowlist
carries them with their class.

| row | class | workload -> target | evidence | edge controls | verdict |
| --- | --- | --- | --- | --- | --- |
| M1 | runtime-request | mctl-api Argo CD client -> ops | `bootstrap/templates/mctl-platform/mctl-api.yaml:113`; mctl-api `cmd/api/main.go:2138@654514096` | ops line | **transport decided, not migrated** (authenticated internal TLS, #3327; `docs/runbooks/argocd-internal-api.md`; `ARGOCD_URL` stays `https://ops.mctl.ai` until a later GO) |
| M2 | runtime-request | mctl-agents Temporal workers (admins) -> api | mctl-agents `orchestrator/temporal/mctl_client.py:15`, `orchestrator/work_context/client.py:89`, https-only at `:172@f7df0f8d8` | api line | **blocked: code-first** (https-only clients). Covered by the owner decision once the code ships. |
| M3 | runtime-request | mctl-agents Argo pods -> api | `argo-workflows/cluster-templates/wft-lifecycle-bootstrap.yaml:289` (deliberately unset), same code defaults as M2 | api line | **blocked: code-first** (as M2) |
| M4 | runtime-request | mctl-agents usage collector -> api | `argo-workflows/cluster-templates/cwft-mctl-agents-usage-collector.yaml:167`; mctl-agents `orchestrator/usage_ledger.py:121,505@f7df0f8d8` | api line | **blocked: code-first** (the usage ledger refuses a non-https base URL when it holds a token) |
| M5 | runtime-request | Argo exit-handler `curl` -> api `/api/v1/incidents`, `/incidents/resolve-by-fingerprint` | `argo-workflows/cluster-templates/cwft-mctl-agents-implement.yaml:1533,1548`, `cwft-mctl-agents-investigate.yaml:1584,1594`, `cwft-mctl-agents-run.yaml:1604,1614`, `cwft-mctl-agents-shepherd.yaml:2000,2034` | api line | **migrated in PR A (#3308)**; Cloudflare, 7 days before -> after: 1,790 -> 0 (see below) |
| M6 | runtime-request | Claude Agent SDK sessions in mctl-agents -> api `/mcp` | mctl-agents `config/settings.py:223@f7df0f8d8` (constant, no env override) | api line | **blocked: code-first** (make the constant configurable) |
| M7 | runtime-request | mctl-telegram prod (labs) work context and assistant registry -> api | `services/labs/mctl-telegram/values.yaml:581`; mctl-telegram `internal/config/config.go:880`, `cmd/server/main.go:338,663@51d980908` | api line | **migrated in PR F (#3310)**; Cloudflare, 7 days before -> after, M7 and M8 together: `human-input` 20,620 -> 0, `assistant-catalog` 5,200 -> 0 (see below) |
| M8 | runtime-request | mctl-telegram-preview (labs) -> api | `services/labs/mctl-telegram-preview/values.yaml:474`; code as M7 | api line | **migrated in PR F (#3310)**; Cloudflare counts are not separable from M7 (see the M7 row and below) |
| M9 | runtime-request | mctl-glovo C2 server JWKS -> api | mctl-glovo `internal/config/config.go:19@11fed9a88` (constant) | api line | **blocked: code-first** (make the JWKS URL configurable; the issuer stays public) |
| M10 | runtime-request | ZITADEL Actions v2 targets -> api `/api/v1/webhooks/zitadel/*` | `helm-charts/zitadel-iac/iac/customers.tf:37,256,265,274` | api line | **migrate later in its own PR**. The target is mctl-api, so the owner decision covers it, but it is not in the first wave. Replacing a target rotates its signing key (two-key procedure in `customers.tf:245-250`). It also needs an egress rule from the ZITADEL pod to mctl-api:8080 (`zitadel` runs `default-deny-egress`) and an mctl-api ingress rule for that pod. The calls show up as about 0.4k `POST /api/v1/webhooks/zitadel/*` a week from cluster egress. |
| M11 | runtime-request | mctl-api support A2A client -> support | `bootstrap/templates/mctl-platform/mctl-api.yaml:216`; mctl-api `internal/mcp/support.go:108@654514096` (https unless loopback) | support line | **blocked: owner decision** (support A2A) and code-first |
| M12 | runtime-request | mctl-support (admins) REST and MCP clients -> api | `services/admins/mctl-support/values.yaml:86`; mctl-support `src/mctl_support/config.py:310`, `__main__.py:32`, `app.py:87@f16c86589` | api line | **migrated in PR E (#3309)**; Cloudflare shows no request attributable to it either before or after, so the counts do not prove the migration (see below) (`MCTL_AUTH_ISSUER` stays: identifier) |
| M13 | runtime-request | Backstage Vault client -> secrets | `bootstrap/templates/mctl-platform/mctl-portal.yaml:53,528` | secrets line | **blocked: owner decision** (Vault) |
| M14 | runtime-request | coolify-mcp (labs) Vault client -> secrets | `services/labs/coolify-mcp/values.yaml:61`; mctl-coolify-mcp `src/lib/vault.ts:83@d32af522a` | secrets line | **blocked: owner decision** (Vault) |
| M15 | runtime-request | Backstage work-items, tenant-backend and customer sign-in resolution -> api | `bootstrap/templates/mctl-platform/mctl-portal.yaml:606`; mctl-portal `plugins/work-items-backend/src/plugin.ts:24`, `plugins/tenant-backend/src/plugin.ts:137`, `packages/backend/src/zitadelAuthModule.ts:496@504adbf87` | api line | **migrated in PR C1 (#3311)**; Cloudflare shows no Backstage request either before or after, so the counts do not prove the migration (see below) |
| M16 | runtime-request | Backstage custom-domains plugin -> api | unset in gitops; mctl-portal `plugins/custom-domains-backend/src/plugin.ts:21,56@504adbf87` | api line | **migrated in PR C1 (#3311)** (`customDomains.baseUrl` set explicitly); Cloudflare shows no Backstage request either before or after, so the counts do not prove the migration (see below) |
| M17 | runtime-request | Backstage scaffolder Argo Workflows module -> workflows | `bootstrap/templates/mctl-platform/mctl-portal.yaml:540` | workflows line | **blocked: owner decision** (not mctl-api; the backend is TLS today) |
| M18 | runtime-request | mctl-getmatch (labs) feed poller -> tg `/mcp` | unset in `services/labs/mctl-getmatch/values.yaml`; mctl-getmatch `src/config.ts:50@eaf8618f6` | tg line | **blocked: owner decision** (tg MCP); verify U5 first |
| M19 | runtime-request | pa-server (labs) -> tg token, revoke, MCP | `services/labs/pa-server/values.yaml:136-140`; mctl-telegram `internal/config/config_pa_tools.go:298,309@51d980908` | tg line | **blocked: owner decision** and code-first (https-only, host allowlist) |
| M20 | runtime-request | pa-server (labs) -> alice token, revoke, MCP | `services/labs/pa-server/values.yaml:124-128`; code as M19 | alice line | **blocked: owner decision** and code-first |
| M21 | runtime-request | mctl-telegram-preview PA -> its own tg-preview host | `services/labs/mctl-telegram-preview/values.yaml:407-411`; code as M19 | tg-preview line | **blocked: owner decision** and code-first |
| M22 | runtime-request | mctl-telegram-preview PA -> alice | `services/labs/mctl-telegram-preview/values.yaml:389-393`; code as M19 | alice line | **blocked: owner decision** and code-first |

### Wave 1 before and after (Cloudflare, read 2026-12-28 UTC)

Method:
- Cloudflare GraphQL `httpRequestsAdaptiveGroups` on zone `mctl.ai`, host
  `api.mctl.ai`, filtered to the cluster node egress and grouped by date, user
  agent, method, path and status. All four nodes are older than every window used here.
- The figures are sampled estimates. In the "before" window the sample
  interval was about 10, so counts come in steps of 10 and a few calls can be
  missed entirely. In the 7-day "after" window it was about 1.
- Before: 2026-11-29 00:00Z to 2026-12-06 00:00Z (7 days), still retained at
  the time of the query (about 31 days are kept).
- After: 2026-12-21 23:00Z to 2026-12-28 23:00Z (7 days). A wider window,
  2026-12-11 00:00Z to 2026-12-28 23:00Z, which starts after the last of the
  four merges, gives the same zeros.
- Merged (UTC): PR C1 #3315 on 12-06 21:33, PR A #3317 on 12-06 21:39, PR E
  #3318 on 12-06 21:45, PR F #3316 on 12-10 20:44. The last hours with a
  matching request were 12-06 21:00 for M5 and 12-10 20:00 for M7 and M8.

The request counters of mctl-api itself (`http_requests_total`, 7 days to
2026-12-28 23:00Z) are given as the activity check. They count requests by
route and do not name the caller.

| rows | traffic counted | before | after | what the zero is worth |
| --- | --- | --- | --- | --- |
| M5 | `curl`, `/api/v1/incidents*` | 1,790 (all `resolve-by-fingerprint`) | 0 | The route is still in use: mctl-api counted 982 `resolve-by-fingerprint` requests. Exit-handler logs with a 2xx answer on the internal URL are recorded on #3308 (2026-12-13). |
| M7, M8 | `Go-http-client`, `/api/v1/human-input*` | 20,620 | 0 | The poll continued: mctl-api counted 20,158 `GET /api/v1/human-input`. |
| M7, M8 | `Go-http-client`, `/api/v1/assistant-catalog*` | 5,200 | 0 | mctl-api counted 8,092 definition reads. |
| M12 | `python-httpx`, `/api/v1/whoami` and `/mcp` | 0 | 0 | Not proof. No activity of this caller was visible before or after. |
| M12 | `python-httpx`, `/api/v1/agent-run-tokens*` | 320 | 7 | Not attributable: mctl-agents uses the same paths and user agent. |
| M15, M16 | any user agent on `/api/v1/work-items*`, `/api/v1/domains*`, `/api/v1/surface-*`, excluding the Python clients | 0 | 0 | Not proof. No Backstage request was seen before or after. |

Notes:
- M7 and M8 share the node egress, the user agent and the paths, so
  Cloudflare cannot tell prod from preview.
- The "before" figures of M5 and M7/M8 are a new query of the window of the
  2026-12-06 table below. They do not match that table exactly (about 1,975,
  20.2k and 5.7k): both are sampled, and the table gives its window by date
  only.
- M12: there is no usable "before" value. Of the paths #3309 names for this
  count, the only one with traffic is shared with mctl-agents.
- M15, M16: the pre-merge zero was checked over 2026-11-28 00:00Z to
  2026-12-06 21:30Z. The custom-domains status codes that #3311 asked to
  record before the merge were not recorded, and with no request at Cloudflare
  they cannot be recovered from it. mctl-api counted 248
  `GET /api/v1/domains` in the after week, but the counter does not say who
  sent them, so it is not evidence for M16.
- Outside these rows' callers, the after week also has 9
  `/api/v1/assistant-catalog*` requests from the node egress with user agent
  `mctl-mcp-runtime` (2026-12-26), a caller that section 5 does not list.

### Cluster egress traffic by user agent (Cloudflare, 2026-11-29 to 2026-12-06)

Method:
- Cloudflare GraphQL `httpRequestsAdaptiveGroups` (sampled), filtered to the
  cluster nodes' egress addresses and grouped by host, user agent, method,
  path and status;
- each path matched to the client code that builds it.

Traefik access logs were not used. Counts are approximate.

| traffic | finding | class and verdict |
| --- | --- | --- |
| `tg.mctl.ai` `ChatGPT-User`, `Perplexity-User`, `Claude-User` (about 1,000 each) | All `GET`/`POST /mcp` answered 401, about 1,008 per user agent: one per run of the 10-minute canary. Source: the mctl-telegram canary's login-path edge check, which sends exactly these user agents (mctl-telegram `cmd/canary/loginpath.go:50@51d980908`; CronJob `*/10` at `services/labs/mctl-telegram/values.yaml:1032`). The rest of the traffic with these user agents comes from outside the cluster (the AI connectors themselves). | `outside-in-probe`, **not migrating** (it tests the public path on purpose, #3280) |
| `tg.mctl.ai` `node` (about 14.2k) | All `/mcp`: about 10.2k `POST`, roughly one a minute, plus about 3.9k `GET`. That matches the 60-second poll of the only node caller found. | M18 |
| `api.mctl.ai` `claude-code` (about 3.7k) | All `POST /mcp` with the agent-SDK user agent. | M6 |
| `api.mctl.ai` `curl` (about 2.0k) | 1,972 `POST /api/v1/incidents/resolve-by-fingerprint` and 3 `POST /api/v1/incidents`. Nothing else, so U3 (unexplained curl) is empty in this window. | M5 |
| `ops.mctl.ai` `Go-http-client` (about 81k) | Only Argo CD API reads (`/api/v1/applications[/...]`, `/api/v1/projects/...`). | M1 |
| `api.mctl.ai` `Python-urllib` (about 42.8k) | Mostly `POST /api/v1/execution-requests/claim` (about 39.9k; mctl-agents `orchestrator/work_context/client.py:77@f7df0f8d8`), plus work-item, lifecycle and approval calls. | M2, M3 |
| `api.mctl.ai` `python-httpx` (about 37.6k) | Lifecycle ownership, usage records, agent config reads, executions and operations. | M2 to M4 |
| `api.mctl.ai` `Go-http-client` (about 26.5k) | Three callers:<br>- `GET /api/v1/human-input`, about 20.2k: mctl-telegram `internal/workctx/humaninput.go:199@51d980908`, M7/M8;<br>- `/api/v1/assistant-catalog...`, about 5.7k: `internal/assistantregistry/client.go:90`, M7/M8;<br>- `POST /api/v1/webhooks/zitadel/*`, about 0.4k: M10.<br>The rest is `GET /.well-known/jwks.json` (about 0.2k). Its caller is most likely M9, but no user agent is unique to it, so this attribution is inferred. | M7/M8, M10, M9 |
| `tg.mctl.ai` `Go-http-client` (about 4.5k) | Two callers:<br>- `GET /.well-known/oauth-authorization-server`, about 1.0k: one per canary run (mctl-telegram `cmd/canary/main.go:190@51d980908`);<br>- `/mcp`, token and revoke calls: the PA tool client. | canary: `outside-in-probe`, not migrating; the rest: M19 |
| `tg-preview.mctl.ai`, `alice.mctl.ai` `Go-http-client` (about 0.7k, 0.8k) | `/mcp`, token, revoke, metadata. | M21; M20, M22 |
| `secrets.mctl.ai` `node` (about 0.4k) | Only the `coolify-mcp-users` mount and Kubernetes auth login. | M14 |
| `auth.mctl.ai` `Go-http-client` (about 0.4k) | OIDC discovery, token, JWKS and userinfo. | Out of scope here: #3282 |

## 6. Allowlist reconciliation (task 3)

This audit adds no inventory file of its own. The machine-readable list is
#3284's `platform-gitops/governance/public-endpoint-dependencies.yaml`, which
is not on `main` at the commit above.

Until it lands, this table is the record. When it lands:
- every `runtime-request` row above (M1 to M22) is in it as
  `pending-migration` with `tracked_by: mctlhq/mctl-gitops#3279`;
- each migration PR removes its own entries and updates its line here;
- rows of the other classes carry their class and reason there, not a
  `pending-migration` entry.

Two limits of that file, to keep in mind when reconciling:
- It is built from rendered manifests, so it cannot see a public URL that
  is only a code default or lives in Terraform. M6, M7, M8, M9, M16 and M18
  (code defaults) and M10 (`helm-charts/zitadel-iac`) stay recorded here
  until they migrate.
- Its first baseline (2026-12-06) lists almost every finding as
  `pending-migration`, identifiers and link bases included (for example
  mctl-support's `MCTL_AUTH_ISSUER` and Backstage's `app.baseUrl`). Those
  entries need the class given in the static inventory, not a migration.

## 7. Migration order

| PR | rows | target | depends on |
| --- | --- | --- | --- |
| A | M5 | mctl-api | this runbook |
| E | M12 | mctl-api | this runbook |
| F | M7, M8 | mctl-api, a new ingress rule for the two telegram pods | this runbook |
| C1 | M15, M16 | mctl-api, a new ingress rule for the Backstage pod | this runbook |
| later | M10 | mctl-api, ZITADEL egress and signing-key rotation | A, E, F, C1 landed |
| code-first | M2, M3, M4, M6, M9 | mctl-api | a change in mctl-agents or mctl-glovo first |
| decided, not migrated | M1 | authenticated internal TLS to Argo CD | design `docs/runbooks/argocd-internal-api.md`; live `ARGOCD_URL` stays public until a later GO |
| blocked | M11, M13, M14, M17, M18 to M22 | non-mctl-api | a separate owner decision on #3279 |
