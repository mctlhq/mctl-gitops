# Tasks: issue-1184-perf-edge-configurable-trusted-internal

- [ ] 1. Add `orchestrator/mctl_api_transport.py` with `PUBLIC_DEFAULT`, `TRUSTED_INTERNAL_ORIGIN`, `MODE_ENV`, `BASE_URL_ENV`, `TransportConfigError`, `MctlApiOrigin`, `resolve_base_url`, `check_request_url`, `no_redirect_opener`, `httpx_client_kwargs` and `describe` (standard library only, plus a lazy httpx-free API). — DoD: the rules in design.md section 1 are implemented, no error message includes a token, and `ruff` and `mypy` are clean.
- [ ] 2. (depends on 1) Adopt it in the urllib clients: `work_context/client.py`, `lifecycle/client.py`, `lifecycle/claim.py`, `security_findings/client.py`, `action_approvals.py`, `commerce.py`. Keep the `api_base()`/`_api_base()` names, and map `TransportConfigError` to each client's `*Unavailable`. — DoD: no `startswith("https://")` is left in these files, each uses `check_request_url` and the shared no-redirect opener, and the existing tests pass unchanged.
- [ ] 3. (depends on 1) Adopt it in the httpx and producer paths: `evidence_producer.writer_credentials`, `usage_ledger.UsageRecorder` and `_default_post`, and `run_usage_collector.py` (:511, :677). Make `follow_redirects=False` explicit, and set `trust_env=False` in internal mode. — DoD: an invalid config gives the existing "off" reason and posts nothing, and an internal origin posts to `http://mctl-api.mctl-api.svc.cluster.local:8080/api/v1/usage/records`.
- [ ] 4. (depends on 1) In `temporal/mctl_client.py`, add `mctl_api_origin()` and `async_client(timeout)`, keep `MCTL_API_BASE_URL` as a non-raising alias, and switch `activities/argo.py`, `delegated_approval.py`, `deploy_state.py`, `identity.py`, `incidents.py`, `lifecycle.py`, `lifecycle_reconcile.py`, `registry.py`, `state.py` and `run_issue_directive_poller.py` to `async_client`. Update `run_shepherd.py:176,262`. — DoD: no `httpx.AsyncClient(base_url=MCTL_API_BASE_URL` is left, and every activity's base URL is validated.
- [ ] 5. (depends on 4) Startup fail-closed: `orchestrator/temporal/worker.py` and the dispatcher entry point resolve the origin at startup, exit non-zero on `TransportConfigError`, and log `describe(origin)` once. — DoD: a worker started with `MCTL_API_TRANSPORT=internal` and no URL exits non-zero with a message naming `MCTL_API_BASE_URL` and the expected origin.
- [ ] 6. Documentation: add `MCTL_API_TRANSPORT` and the trusted origin to the README env section (or `docs/`), noting that it is cluster-only and the default is public. Add a CHANGELOG entry through a conventional commit (`feat(transport): ...`). — DoD: the docs name the single trusted origin and say non-cluster usage is unchanged.
- [ ] 7. Record the rollout handoff: in the PR description, give the pinned commit, the release dependency (the first release tag that contains this change), and the GitOps rollout plan (narrow NetworkPolicy, order M4 then M2 then M3, negative auth, no-fallback check, 24h Cloudflare counts, rollback) from design.md section 4. Link mctlhq/mctl-gitops#3279. — DoD: the PR body contains the plan, and this PR changes no production config.

## Tests

- [ ] T1. `tests/test_mctl_api_transport.py`, defaults: no env gives `https://api.mctl.ai`, public mode; `https://api.example.test/` gives a base without the trailing slash; an https URL with a path is accepted.
- [ ] T2. Approved internal target: `MCTL_API_TRANSPORT=internal` with `http://mctl-api.mctl-api.svc.cluster.local:8080` (and with a trailing `/`) gives `internal=True`.
- [ ] T3. Negative URLs, parametrized: internal mode with a missing or empty URL, `https://api.mctl.ai`, `http://mctl-api.mctl-api.svc.cluster.local` (no port), `:8081`, `http://mctl-api.mctl-api.svc:8080`, `http://other.ns.svc.cluster.local:8080`, `http://mctl-api.mctl-api.svc.cluster.local.evil.com:8080`, `http://u:p@mctl-api.mctl-api.svc.cluster.local:8080`, a path, a query, a fragment, an uppercase scheme trick, embedded whitespace or newline, `ftp://`. Public mode with an `http://` value, the trusted origin included. An unknown mode value. Every case raises `TransportConfigError`, and the message holds no token.
- [ ] T4. Redirects: with a local `http.server` (or a mocked opener or `httpx.MockTransport`) answering 302 to another host, each urllib client returns the non-2xx/unknown answer and the redirect target gets no request. The `async_client` and `usage_ledger` posts do not follow it.
- [ ] T5. Auth preserved: in both modes, the `Authorization` header and scope headers are byte-identical for `WorkItemClient`, `OwnershipClient`, the Temporal `auth_headers()` and the usage-writer post. A missing token still answers unavailable with no request sent.
- [ ] T6. No public fallback: in internal mode, a connection error from the internal origin produces unavailable, and the mocked transport records no request to `api.mctl.ai`.
- [ ] T7. Proxy bypass: in internal mode with `HTTPS_PROXY`/`HTTP_PROXY` set and no `NO_PROXY`, the request goes to the internal origin directly (the urllib opener has no proxy, and httpx uses `trust_env=False`).
- [ ] T8. Dispatcher polling regression: `orchestrator/temporal/dispatcher.py` with a `WorkItemClient` in internal mode claims, fulfils and rejects against the internal origin through a mocked transport, and existing dispatcher tests pass.
- [ ] T9. Usage ledger regressions: the existing `UsageRecorder` and `run_usage_collector` tests pass. The internal origin delivers. A public-mode `http://` URL keeps today's "not https" off reason.
- [ ] T10. Subprocess secrets (#717): with `MCTL_API_TRANSPORT=internal`, the SDK session env from `options.py` still has `MCTL_TOKEN` and `MCTL_USAGE_WRITER_TOKEN` blanked.
- [ ] T11. Worker startup: `worker.py`'s startup check exits non-zero on an invalid internal config, and starts normally with the default config.
- [ ] T12. Update tests that monkeypatch `temporal.mctl_client.MCTL_API_BASE_URL` to patch `mctl_api_origin`, and confirm the full `pytest` suite is green.

## Rollback

Code: revert the single PR. The new mode is opt-in, so before the GitOps
rollout no deployed behaviour depends on it, and a revert only drops the
centralized validation. After the GitOps rollout, roll back by reverting the
mctl-gitops env change: unset `MCTL_API_TRANSPORT`, or set it to `public`,
and drop the internal `MCTL_API_BASE_URL`. Workers and new workflow pods
return to `https://api.mctl.ai`. Revert the NetworkPolicy narrowing only if
it blocks traffic, and record the 24h Cloudflare counts around the rollback.
