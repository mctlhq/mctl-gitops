# Spike: Argo CD internal API transport and access proof (M1)

## Context

Issue mctl-gitops#3327 (parent #3279, epic mctlhq/.github#462, ADR 0005
edge independence) is the M1 row of the in-cluster caller audit in
`docs/runbooks/in-cluster-service-discovery.md`. mctl-api calls the Argo CD
API through the public host. `ARGOCD_URL: https://ops.mctl.ai` is set at
`platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml:113`, so
each call goes pod -> Cloudflare -> Hetzner LB -> Traefik -> argocd-server.
`ops.mctl.ai` is the highest-volume host in that audit: about 81k
`Go-http-client` requests a week from cluster egress, all of them Argo CD
API reads (section 5 of the runbook). The runbook marks M1 "blocked: owner
decision". The 2026-12-06 owner decision accepted plaintext only for targets
that are the mctl-api Service. It explicitly excluded the Argo CD API.

The issue is a P1 "GO WITH AMENDMENTS" for **design and read-only evidence
only**. It does not approve plaintext. The spike must establish these facts:
- who actually calls (attribution of the 81k);
- the Service and port;
- the backend protocol;
- how the mctl-api Argo CD client behaves;
- the token and its RBAC;
- the edge controls of `ops.mctl.ai`;
- the network paths.

It must then compare authenticated internal TLS with explicitly scoped
plaintext for the owner's threat-model decision. It must also specify the
access contract a later migration must follow: a narrow mctl-api pod
selector, namespace and target port, negative access and auth tests, no
fallback, rollback, and before/after telemetry. The output is one
design/runbook PR. Production routing, NetworkPolicy and Argo CD
configuration stay unchanged until the owner approves a transport and a
separate migration proposal lands.

## User stories

- AS the platform owner I WANT a written comparison of internal TLS and
  scoped plaintext for the Argo CD API, grounded in measured facts, SO THAT
  I can take the M1 transport decision on #3279 without guessing.
- AS the engineer of the later M1 migration I WANT the exact pod selector,
  namespace, port, tests, rollback and telemetry already specified SO THAT
  the migration PR is mechanical and reviewable against a fixed contract.
- AS an operator I WANT read-only probe commands with recorded results SO
  THAT the evidence can be re-run after an Argo CD or mctl-api upgrade.

## Acceptance criteria (EARS)

- WHEN the spike PR is opened THE SYSTEM SHALL add exactly one new runbook,
  `docs/runbooks/argocd-internal-api.md`. It SHALL also update the M1 row and
  the `ops.mctl.ai` line of `docs/runbooks/in-cluster-service-discovery.md`,
  plus one pointer line in `CLAUDE.md`. It SHALL change no file under
  `platform-gitops/` or `infrastructure/`.
- WHEN the runbook names the caller of the about 81k weekly `ops.mctl.ai`
  `Go-http-client` requests THE SYSTEM SHALL back the attribution with
  evidence: argocd-server access logs or Cloudflare groups by path, matched
  to client code pinned as `path:line@sha`. It SHALL also reconcile the
  attribution with the "~3.2k calls over 72h" figure in the header of
  `platform-gitops/argocd/templates/networkpolicy.yaml`. If they cannot be
  reconciled, it SHALL record the remainder as unattributed and not assign it.
- WHEN the runbook states the target THE SYSTEM SHALL name:
  - the Service (`argocd-server.argocd`), its port and targetPort as
    observed live;
  - the backend protocol Traefik uses (HTTP, because
    `server.insecure: true` in `platform-gitops/argocd/values.yaml`);
  - whether the mctl-api client uses the REST/JSON API over HTTP/1.1 or gRPC
    / gRPC-web.
- WHEN the runbook describes authentication THE SYSTEM SHALL record:
  - that the token is the `mctl-api` Argo CD account (`apiKey`), delivered
    as `ARGOCD_TOKEN` from Vault `platform/mctl-api/argocd-token`;
  - that its RBAC is `applications, get, */*` and `projects, get, *`;
  - that Argo CD returns the same status codes for a missing, invalid and
    unauthorized token on the Service path as on the public path.
- WHEN the runbook compares transports THE SYSTEM SHALL evaluate at least
  three options against the same criteria:
  - (A) scoped plaintext to `argocd-server:80`;
  - (B) a TLS-terminating, path- and verb-restricted proxy with an internal
    CA, following the `auth-internal` pattern;
  - (C) TLS on argocd-server itself (`server.insecure: false`).
  The criteria are: threat model, verb/path restriction, CA distribution,
  mctl-api code changes, Ingress impact, failure modes and operational cost.
  The runbook SHALL state a recommendation and leave the decision to the
  owner.
- WHEN the runbook specifies the future access rule THE SYSTEM SHALL name:
  - namespace `mctl-api`;
  - pod selector `app.kubernetes.io/name: mctl-api` combined with the
    namespace selector in one `from` element;
  - the target port (8080 for options A and C, the proxy port for B);
  - the target policy (a new policy next to `allow-argocd-mcp-to-server` in
    `platform-gitops/argocd/templates/networkpolicy.yaml`, or on the proxy
    pods for B).
- WHEN the runbook specifies tests THE SYSTEM SHALL include:
  - T2 NetworkPolicy both ways: the named mctl-api pod connects, and an
    unnamed pod in `mctl-api` and a pod in a tenant namespace do not;
  - T3 401 without or with an invalid token, and 403 on a verb outside the
    RBAC (for example sync), identical on both paths;
  - T4 no fallback to `ops.mctl.ai` when the internal path fails.
- WHEN the runbook specifies telemetry THE SYSTEM SHALL define:
  - before/after queries: the Cloudflare `ops.mctl.ai` count by user agent
    and path from cluster egress, and argocd-server request counts by peer;
  - the expected after-state: the `ops.mctl.ai` Go-http-client count from
    cluster egress drops to the unattributed remainder;
  - the window: 24h before and 24h after.
- WHILE the spike is open THE SYSTEM SHALL keep:
  - `ARGOCD_URL`;
  - all NetworkPolicies in `argocd` and `mctl-api`;
  - argocd-server `server.insecure`;
  - the Cloudflare rules.
  Every probe SHALL be read-only: port-forward or an ephemeral `kubectl run`
  pod in a namespace the current policies already admit, with no new
  credential minted.
- IF a probe cannot be run or a source cannot be read THEN THE SYSTEM SHALL
  record the gap as "not observed" in the runbook and SHALL NOT record it as
  absent.
- IF the owner has not recorded a transport decision for M1 on #3279 THEN
  THE SYSTEM SHALL keep the M1 verdict "blocked: owner decision" in
  `in-cluster-service-discovery.md` and SHALL NOT open a migration PR.

## Out of scope

- Changing `ARGOCD_URL`, adding a NetworkPolicy rule, deploying a proxy or
  CA, or flipping `server.insecure` (that is the later migration proposal).
- Other Argo CD API callers: `labs/argocd-mcp` (already internal), the
  `argocd-freshness` GitHub workflow (external client), the blackbox probe of
  `ops.mctl.ai/healthz` (outside-in probe), GitHub `/api/webhook`, UI users.
- Changes to the `mctl-api` Argo CD account RBAC or token rotation.
- Rows M11, M13, M14, M17 to M22 (other non-mctl-api targets).
- mctl-api code changes. The spike may file a follow-up issue in mctl-api if
  a custom CA or a fail-closed base URL is needed.

## Open questions

- Attribution: the networkpolicy header measured about 3.2k mctl-api calls
  in 72h (2026-10-12), but Cloudflare saw about 81k Go-http-client requests a
  week (2026-11-29 to 12-06). Is the growth all mctl-api (new sync-window,
  health-gate or stats-dashboard reads), or is there a second Go caller in
  the cluster? The spike measures this and does not assume.
- The owner's transport decision for the Argo CD API is pending on #3279.
  This proposal recommends option B and does not decide.
- Does the mctl-api Argo CD client (`cmd/api/main.go:2138@654514096` per the
  runbook) accept an extra CA bundle without replacing the public roots, and
  does it reject a non-https base URL? This decides whether option B or C
  needs a code-first change in mctl-api.
- CA distribution (trust-manager or a per-namespace CA copy) is still open
  for #3282. Option B should reuse whatever #3282 chooses.
- The deployed state of mctl-api could not be read through MCP in this run
  (see design.md). The live Service ports and pod labels must be confirmed
  by the spike's probes.
