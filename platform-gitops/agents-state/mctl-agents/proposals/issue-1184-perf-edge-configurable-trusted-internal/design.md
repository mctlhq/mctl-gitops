# Design: issue-1184-perf-edge-configurable-trusted-internal

## Current state

Clone HEAD is `f7df0f8d89f0c0c7a0067ec8c6a7d4c0ce3261f2`, the same commit
(`f7df0f8d8`) the mctl-gitops discovery runbook pins for mctl-agents.

Base URL resolution is copied in many places, each with its own https check:

| client | base resolution | scheme check | transport |
| --- | --- | --- | --- |
| `orchestrator/work_context/client.py` `WorkItemClient` (dispatcher claim polling, work items, intents, snapshots) | `api_base()` :89, `MCTL_API_BASE_URL` default `https://api.mctl.ai` | `startswith("https://")` :168-172 | urllib, `_no_redirect_opener` :101 |
| `orchestrator/lifecycle/client.py` `OwnershipClient` | `api_base()` :60 | :109-112 | urllib, no-redirect |
| `orchestrator/lifecycle/claim.py` | `api_base()` :143 | :167 | urllib, no-redirect |
| `orchestrator/security_findings/client.py` | `api_base()` :67 | :204 | urllib, no-redirect |
| `orchestrator/action_approvals.py` | `_api_base()` :269 | :378 | urllib, no-redirect |
| `orchestrator/commerce.py` | inline :632 | :648 | urllib, sets `CLIENT_USER_AGENT` for Cloudflare :653 |
| `orchestrator/evidence_producer.py` `writer_credentials` (also used by `decision_records.py:759`) | `BASE_URL_ENV`/`DEFAULT_BASE_URL` :101-102 | :1009 | httpx |
| `orchestrator/usage_ledger.py` `UsageRecorder` | `DEFAULT_BASE_URL` :121 | :505, only when a token is held | `httpx.post` :421 (default no redirects) |
| `orchestrator/run_usage_collector.py` (M4) | :677 | :511 | httpx |
| `orchestrator/run_shepherd.py` legacy dev-loop liveness | `MCTL_API_URL` from `temporal/mctl_client` :176 | :262 | urllib, no-redirect |
| `orchestrator/temporal/mctl_client.py` (M2) | module constant `MCTL_API_BASE_URL` :15, read at import | **none** | consumers use `httpx.AsyncClient(base_url=MCTL_API_BASE_URL)` in `activities/argo.py:249`, `delegated_approval.py:272`, `deploy_state.py:252`, `identity.py:189`, `incidents.py:62`, `lifecycle.py:284,489`, `lifecycle_reconcile.py:381`, `registry.py:78`, `state.py:88`, and `run_issue_directive_poller.py:490` |
| `orchestrator/context_assembly.py:1069` | `work_context.client.api_base()` | via WorkItemClient | - |

Notes:
- The Temporal activities path has **no scheme check at all**. An `http://`
  value would already be accepted there with the bearer token. Centralizing
  closes that gap.
- httpx defaults to `follow_redirects=False`, but no call states it.
  `scout/feeds.py:361` is the only `follow_redirects=True`, and it is not an
  mctl-api client.
- Secrets in subprocesses: `options.py:1230-1242`
  (`agent_env_without_mctl_token`) and `usage_ledger.py:389`
  (`agent_env_without_writer_token`) blank the tokens in an SDK session's env
  (#717).
- Out of the inventory: `run_token.py:92` derives its base from
  `MCTL_MCP_URL` (M6). `decide_notify.py:44` builds public browser links.
  `tools/publish_agent_release.py:210` is an operator tool.

Deployed state checked:
- `mctl_get_service_config admins/mctl-agents-worker` showed image tag
  `1.117.5`, `base-service`.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker*/values.yaml`
  (grep): no `MCTL_API_BASE_URL`, `HTTPS_PROXY` or `NO_PROXY` set, so the
  workers use the code default `https://api.mctl.ai`. They take `MCTL_TOKEN`
  from a secret (values.yaml:215-232).
- `argo-workflows/cluster-templates/cwft-mctl-agents-usage-collector.yaml:167`
  sets `MCTL_API_BASE_URL: https://api.mctl.ai`, with
  `HTTPS_PROXY=agent-egress-proxy...:3128` and a `NO_PROXY` that includes
  `.svc.cluster.local` (:130-142).
- `wft-lifecycle-bootstrap.yaml:289` leaves `MCTL_API_BASE_URL` unset on
  purpose.
- `bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`
  (`allow-mctl-api-ingress`, port 8080) admits all of `argo-workflows` and
  all of `admins`. Neither peer is narrowed to the mctl-agents pods.
- `/workdir/mctl-gitops/docs/runbooks/in-cluster-service-discovery.md`
  covers the threat model (section 2), the owner decision of 2026-12-06 that
  allows plaintext to the mctl-api Service, the preconditions (Service
  `mctl-api` port 8080, any `Host` gets the api router, rate limits per
  principal), rows M2-M4 marked code-first, and the Cloudflare counts
  (`Python-urllib` about 42.8k, `python-httpx` about 37.6k).
- `services/admins/mctl-support/values.yaml:91` and
  `bootstrap/templates/mctl-platform/mctl-portal.yaml:609,626` already use
  `http://mctl-api.mctl-api.svc.cluster.local:8080`, which confirms the
  origin.
- Not observed: the live Cloudflare counts as of today, and the mctl-api pod
  labels a narrowed NetworkPolicy would select. The rollout records both
  (see below).

## Proposed solution

### 1. New module `orchestrator/mctl_api_transport.py`

It depends only on the standard library, so the Temporal workers and urllib
clients can import it without httpx or settings.

```python
PUBLIC_DEFAULT = "https://api.mctl.ai"
TRUSTED_INTERNAL_ORIGIN = "http://mctl-api.mctl-api.svc.cluster.local:8080"
MODE_ENV = "MCTL_API_TRANSPORT"      # "" | "public" | "internal"
BASE_URL_ENV = "MCTL_API_BASE_URL"

class TransportConfigError(ValueError): ...      # message never contains a token

@dataclass(frozen=True)
class MctlApiOrigin:
    base: str            # no trailing slash
    internal: bool

def resolve_base_url(env: Mapping[str, str] = os.environ, *, explicit: str | None = None) -> MctlApiOrigin
def check_request_url(origin: MctlApiOrigin, url: str) -> None   # url must start with origin.base + "/"
def no_redirect_opener(origin: MctlApiOrigin) -> urllib.request.OpenerDirector
def httpx_client_kwargs(origin: MctlApiOrigin) -> dict  # base_url, follow_redirects=False, trust_env=not internal
def describe(origin) -> str   # one log line, emitted once per process
```

Rules in `resolve_base_url`:
- Mode `""` or `public`: the value is `explicit`, then `env[BASE_URL_ENV]`,
  then `PUBLIC_DEFAULT`. The value must parse with `urllib.parse.urlsplit` as
  `https`, with a non-empty hostname and no userinfo, query, fragment or
  whitespace. A path is allowed, as today. `http` is refused, the trusted
  origin included.
- Mode `internal`: `explicit` or `env[BASE_URL_ENV]` must be present, and
  after stripping one trailing `/` must equal `TRUSTED_INTERNAL_ORIGIN`
  exactly (scheme, host, port). There is no default and no fallback.
  Anything else raises.
- Any other mode raises.

Each per-client `explicit` base_url (constructor arguments used in tests and
in `context_assembly.work_item_api_base`) goes through the same function, so
a test or caller cannot get around it.

### 2. Adopt it in every in-scope client

- `work_context/client.py`, `lifecycle/client.py`, `lifecycle/claim.py`,
  `security_findings/client.py`, `action_approvals.py`, `commerce.py`: their
  `api_base()`/`_api_base()` delegate to `resolve_base_url().base`, keeping
  the names for import compatibility. In `__init__`, resolve the origin and
  keep it. A `TransportConfigError` is stored and turned into the client's
  existing `*Unavailable` exception on the first `_request`, which keeps the
  "uncertainty is a value, never an exception" contract. The inline
  `startswith("https://")` becomes `check_request_url`. `_no_redirect_opener`
  becomes `mctl_api_transport.no_redirect_opener(origin)`, which in internal
  mode also adds `ProxyHandler({})`. `# noqa: S310` comments now point at the
  central check.
- `evidence_producer.writer_credentials` and `usage_ledger.UsageRecorder`:
  replace the https test with `resolve_base_url(env, explicit=...)`. On error,
  return the existing "off" reason (`MCTL_API_BASE_URL is not ...`) instead
  of sending. `_default_post` passes `follow_redirects=False` explicitly and,
  in internal mode, uses an `httpx.Client(trust_env=False)`.
- `run_usage_collector.py` (M4): same, at :511 and :677.
- `temporal/mctl_client.py` (M2): add `mctl_api_origin()` (cached
  `resolve_base_url()`) and `async_client(timeout)`, which returns
  `httpx.AsyncClient(**httpx_client_kwargs(origin), timeout=timeout)`. Keep
  `MCTL_API_BASE_URL` as a deprecated read-only alias computed without
  raising (it is the base, or `""` on error) so external importers do not
  break. Change every `httpx.AsyncClient(base_url=MCTL_API_BASE_URL, ...)` in
  the activities listed above, and in `run_issue_directive_poller.py:490`, to
  `async_client(...)`.
- `run_shepherd.py:176,262`: use `mctl_api_origin()` and `check_request_url`.
  On a config error, the legacy liveness check keeps its current fail-open
  `LEGACY_UNKNOWN` answer.
- `temporal/worker.py` and the dispatcher entry point: call
  `resolve_base_url()` at startup and exit non-zero on `TransportConfigError`
  (fail closed and visibly, so the pod crashloops instead of polling with a
  bad origin). Log `describe(origin)` once.

### 3. Auth, scopes, secrets

Headers are built exactly as today: `run_token.mctl_api_bearer`,
`read_credential("MCTL_TOKEN")`, `auth_headers()`, and the scope headers from
`run_token.mcp_auth`. Only the origin is new. The new env vars hold no
secrets. The two `agent_env_without_*` functions stay unchanged, and a test
asserts that an SDK session env built in internal mode still has the tokens
blanked. Commerce keeps its `User-Agent`. It does no harm on the internal path.

### 4. Separate GitOps rollout plan (not in this PR)

Recorded here for the mctl-gitops follow-up PR(s) under #3279:
1. **Release dependency:** cut an mctl-agents release that contains this
   change, and bump `mctl-agents-worker{,-exec,-implement}` and the CWFT
   image tags to it, with no env change. The default public mode means this
   bump changes no behaviour.
2. **Narrow NetworkPolicy:** in `mctl-api-netpol.yaml`, replace the
   whole-namespace `admins` and `argo-workflows` peers for port 8080 with
   namespace AND pod selectors for the mctl-agents worker pods and the
   mctl-agents CWFT pods only, or add a dedicated rule and leave the old one
   until the cutover. Keep `traefik` unchanged.
3. **Switch per row:** set `MCTL_API_TRANSPORT=internal` and
   `MCTL_API_BASE_URL=http://mctl-api.mctl-api.svc.cluster.local:8080` on
   M4 (the usage collector) first, then M2 (the workers), then M3 (the CWFTs
   and `wft-lifecycle-bootstrap`). Keep `NO_PROXY` containing
   `.svc.cluster.local`.
4. **Verification:** startup log `mctl-api transport: internal ...`. Check
   negative auth (a request without a token, or with a wrong one, to the
   Service answers 401). Check there is no fallback: with the NetworkPolicy
   temporarily denying, calls fail and no request reaches `api.mctl.ai`. Check
   the dispatcher claim polling and the usage ledger ingest keep succeeding.
5. **24h Cloudflare counts:** record `api.mctl.ai` `Python-urllib` and
   `python-httpx` request counts for the 24h before and after each step. They
   should drop towards zero for the migrated rows.
6. **Rollback:** revert the env change (unset `MCTL_API_TRANSPORT`, or set it
   to `public`). Clients go back to `https://api.mctl.ai` on the next pod or
   workflow start. No code rollback is needed.

## Alternatives

1. **Accept any `http://*.svc.cluster.local` host.** Simpler, but the issue
   and the owner decision explicitly exclude it. Any Service in the cluster
   could then receive a bearer token in plaintext through a bad env value.
   Rejected.
2. **Accept the exact trusted origin whenever `MCTL_API_BASE_URL` equals it,
   with no mode switch.** One fewer variable, but then "missing URL" means
   public default, so a deployment that intends internal mode and loses its
   URL silently falls back to the public edge, which violates "fail closed"
   and "no public fallback". Kept as an open question, not chosen.
3. **Internal TLS (#3282) instead of plaintext.** Adds a cert-manager CA and
   trust distribution to every client. That is out of scope here, and the
   owner decision already covers plaintext to the mctl-api Service. The
   central module would make a later switch to `https://` with a pinned CA a
   one-place change.
4. **Patch each client's `startswith("https://")` in place.** Smallest diff,
   but it keeps about 12 copies of the rule and leaves the Temporal activities
   with no check. Rejected in favour of centralizing.

## Platform impact

- **Backward compatibility:** the default mode is today's behaviour. New
  refusals in public mode: userinfo, query, fragment and whitespace in an
  https base URL. None appear in deployed config, and tests use
  `https://api.example.test`. The Temporal activities newly refuse a
  non-https base in public mode, which was the gap.
- **Migrations:** none. There is no schema or state change.
- **Resource impact:** none. Once rolled out, fewer edge round trips and lower
  latency.
- **Risks and mitigations:**
  - *A token in plaintext to a wrong host:* there is exactly one constant
    origin, it requires the explicit mode switch, and negative tests cover it.
  - *Redirect token replay:* no-redirect is explicit in both stacks, with
    tests that a 3xx is not followed.
  - *Egress proxy interception of the http request:* in internal mode, proxy
    env is ignored (`trust_env=False`, empty `ProxyHandler`).
  - *A worker crashloop after a bad config:* this is intended (fail closed).
    Rollback is an env revert.
  - *Import-time constant consumers:* `MCTL_API_BASE_URL` is kept as an alias,
    and tests are updated to patch the resolver.
  - *Token exposure to tool subprocesses:* unchanged, and asserted by a test
    (#717).
