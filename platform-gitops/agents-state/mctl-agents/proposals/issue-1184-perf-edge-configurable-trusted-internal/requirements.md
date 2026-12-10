# Configurable trusted internal mctl-api transport for worker and workflow clients (M2-M4)

## Context

Every server-to-server mctl-api client in mctl-agents goes to the public edge
today. They default to `https://api.mctl.ai` and refuse anything that is not
`https://`, so traffic from the Temporal workers (`admins`, row M2), Argo pods
(M3) and the usage collector (M4) leaves the cluster, crosses Cloudflare and
comes back in through Traefik. The in-cluster discovery inventory in
mctl-gitops (`docs/runbooks/in-cluster-service-discovery.md`, parent
mctlhq/mctl-gitops#3279) counts about 42.8k `Python-urllib` and 37.6k
`python-httpx` requests a week to `api.mctl.ai` from these clients. It marks
M2-M4 as "blocked: code-first": the owner decision of 2026-12-06 already
accepts plaintext to the **mctl-api Service** under its threat model, but the
mctl-agents code cannot use it yet.

The issue asks for one reviewed code PR in mctl-agents. That PR adds an opt-in
internal transport mode that accepts exactly one plaintext origin,
`http://mctl-api.mctl-api.svc.cluster.local:8080`, and puts URL validation for
every mctl-api client in one place. It keeps today's external HTTPS
behaviour, keeps auth, scopes and the no-redirect behaviour, and keeps service
tokens out of agent tool subprocesses (mctlhq/mctl-agents#717). Deployed
internal mode fails closed with no public fallback. No production
configuration changes in this PR. The GitOps switch is a separate, later
rollout, and this proposal records its plan.

## User stories

- AS a platform operator I WANT the mctl-agents workers, Argo pods and usage collector to call mctl-api through its in-cluster Service SO THAT about 80k requests a week stop crossing the Cloudflare edge and its rate and bot rules.
- AS a security reviewer I WANT plaintext allowed for exactly one explicitly configured mctl-api Service origin, checked in one module SO THAT a typo, a hostile env value or a wildcard `*.svc.cluster.local` can never receive a bearer token in the clear.
- AS an operator running mctl-agents outside the cluster (CLI, tools, tests) I WANT the default behaviour unchanged SO THAT `https://api.mctl.ai` and custom `https://` staging URLs keep working without new configuration.
- AS the owner of the rollout I WANT internal mode to fail closed when its URL is missing or invalid SO THAT a misconfiguration shows up as an error, not as a silent fall back to the public edge.

## Acceptance criteria (EARS)

Transport selection and validation:

- THE SYSTEM SHALL validate every mctl-api base URL used by the in-scope clients (inventory in design.md) through one function, `orchestrator.mctl_api_transport.resolve_base_url`, and one per-request check, `check_request_url`.
- WHILE `MCTL_API_TRANSPORT` is unset or `public` THE SYSTEM SHALL keep today's behaviour: `MCTL_API_BASE_URL` defaults to `https://api.mctl.ai`, and any `https://` origin is accepted.
- WHILE `MCTL_API_TRANSPORT` is unset or `public` IF `MCTL_API_BASE_URL` uses the `http` scheme (the trusted internal origin included) THEN THE SYSTEM SHALL refuse it and send no request.
- WHILE `MCTL_API_TRANSPORT` is `internal` THE SYSTEM SHALL accept exactly the origin `http://mctl-api.mctl-api.svc.cluster.local:8080`, with or without one trailing `/`, and no other value.
- WHILE `MCTL_API_TRANSPORT` is `internal` IF `MCTL_API_BASE_URL` is missing, empty, or anything other than that origin (a different host, port, scheme or path, another `*.svc.cluster.local` Service, or `https://api.mctl.ai`) THEN THE SYSTEM SHALL fail closed: send no request and report the client's existing "unavailable/unknown" outcome, or fail worker startup.
- IF `MCTL_API_TRANSPORT` has any value other than unset, `public` or `internal` THEN THE SYSTEM SHALL fail closed in the same way.
- IF a base URL contains userinfo (`user@`, `user:pass@`), a query string, a fragment, an empty host, a scheme other than `http`/`https`, or a newline or space THEN THE SYSTEM SHALL refuse it in every mode.
- WHILE in internal mode THE SYSTEM SHALL never retry against, or fall back to, `https://api.mctl.ai` or any other origin after a transport error.

Redirects, auth and secrets:

- WHEN mctl-api or anything in between answers a 3xx THE SYSTEM SHALL surface it as a non-2xx answer and not follow it, for both the `urllib` clients and the `httpx` clients (`follow_redirects=False` set explicitly), so no bearer token is replayed to the redirect target.
- THE SYSTEM SHALL send the same `Authorization` header, the same token source (`MCTL_TOKEN`, the run token in enforce mode, `MCTL_USAGE_WRITER_TOKEN`, the evidence-writer token) and the same scope headers in both modes. Only the origin changes.
- WHILE in internal mode THE SYSTEM SHALL not send mctl-api requests through the egress proxy: the internal `httpx` clients set `trust_env=False`, and the `urllib` opener gets an empty `ProxyHandler`.
- THE SYSTEM SHALL keep `MCTL_TOKEN` and `MCTL_USAGE_WRITER_TOKEN` blanked in the env given to an SDK session (`orchestrator/options.py:agent_env_without_mctl_token`, `orchestrator/usage_ledger.py:agent_env_without_writer_token`). The new transport settings carry no credential.

Startup and observability:

- WHEN a Temporal worker (`orchestrator/temporal/worker.py`) or the execution-request dispatcher starts in internal mode with an invalid configuration THE SYSTEM SHALL exit non-zero with a message that names the variable and the expected origin, and never prints a token.
- WHEN a client resolves its base URL THE SYSTEM SHALL log the transport mode and origin once per process (`mctl-api transport: internal http://mctl-api.mctl-api.svc.cluster.local:8080`), so the rollout can confirm it from pod logs.

## Out of scope

- Any change to mctl-gitops: env vars, NetworkPolicy, CWFT templates or worker values. That is the separate rollout described in design.md.
- M6, the Claude Agent SDK MCP endpoint (`config/settings.py` `MCTL_MCP_URL`), and `orchestrator/run_token.py`, which derives its base from `MCTL_MCP_URL`.
- M5, the Argo exit-handler `curl` calls (mctl-gitops PR A).
- `orchestrator/temporal/activities/decide_notify.py` `DEVLOOP_DECIDE_BASE_URL`, which builds browser links and must stay public.
- `tools/publish_agent_release.py` and other operator tools that run outside the cluster. They may adopt the validator in public mode only.
- Internal TLS (mctl-gitops#3282) and every non-mctl-api target (Vault, Argo CD, support, tg, alice).

## Open questions

- Opt-in shape. This proposal uses a separate switch, `MCTL_API_TRANSPORT=internal`, plus `MCTL_API_BASE_URL` set to the exact origin, so a plain `MCTL_API_BASE_URL=http://...` without the switch is still refused. A switch-free design that accepts the exact origin on its own would be simpler. The issue's "explicitly configured" and "missing/invalid URL fails closed" read as a separate deployed-mode flag, so this proposal goes with the switch.
- Should the trusted origin be a code constant (proposed: the owner decision covers exactly one target) or an allowlist env var? A constant means a Service rename needs a release.
- In public mode, should a non-empty path on an https base URL (for example `https://staging.example/api`) be refused? Today it is accepted. Proposed: accept it, for compatibility.
- `orchestrator/run_shepherd.py` reads `MCTL_API_URL` from `temporal/mctl_client.MCTL_API_BASE_URL` at import time. Changing it to the resolver keeps that behaviour, but tests that monkeypatch the module constant must move to the function.
- Release dependency: the GitOps rollout needs an image tag that contains this change. The deployed worker runs `1.117.5` (`mctl_get_service_config admins/mctl-agents-worker`), and the next release-please version is not known yet.
