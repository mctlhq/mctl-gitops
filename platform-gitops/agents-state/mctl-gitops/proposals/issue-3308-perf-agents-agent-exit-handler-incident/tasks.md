# Tasks: issue-3308-perf-agents-agent-exit-handler-incident

All edits are in mctl-gitops. Implementer work is static only: no pod,
port-forward, token or live request.

- [ ] 1. Add the `MCTL_API_URL` env entry (`configMapKeyRef: mctl-platform-config / MCTL_API_URL`,
  no `optional`) after `MCTL_TOKEN` in the `notify-telegram` script env of
  `cwft-mctl-agents-implement.yaml`, `cwft-mctl-agents-investigate.yaml`,
  `cwft-mctl-agents-run.yaml` and `cwft-mctl-agents-shepherd.yaml`, with the
  comment "internal transport only; the public hostname must not come back as
  a fallback" — DoD: four identical entries; `MCTL_TOKEN`, Telegram vars and
  proxy vars unchanged.
- [ ] 2. (depends on 1) In each script, insert the empty-variable guard
  (`if [ -z "${MCTL_API_URL:-}" ]; then echo "ERROR: MCTL_API_URL is empty; incident leg not run" >&2; exit 1; fi`)
  after the Telegram leg and before the incident `if` — DoD: guard present
  once per file, before the first incident curl.
- [ ] 3. (depends on 1) Replace the two `https://api.mctl.ai` URLs per file
  with `${MCTL_API_URL}/api/v1/incidents` and
  `${MCTL_API_URL}/api/v1/incidents/resolve-by-fingerprint`; capture
  `code=$(curl -s -o /dev/null -w '%{http_code}' ...)` and log through
  `case "$code" in 2??) echo "incident|resolve http=$code" ;; *) echo "ERROR: incident leg failed: http=$code" >&2 ;; esac`
  — DoD: no retry, no second request, no `-k`, no default URL; all skip
  branches (implement no-activity, shepherd degraded/status/dry-run) untouched;
  `grep -n 'api.mctl.ai'` over the four files returns nothing.
- [ ] 4. (depends on 3) Keep the final `exit 0` for failed calls and add a
  one-line comment that a failed call is logged and never retried elsewhere,
  and that `exit 0` keeps a Succeeded run Succeeded (Argo 3.7 marks a
  Succeeded workflow Failed when its exit handler fails) — DoD: the run
  template's existing "Non-zero curl exit shouldn't fail this onExit step"
  comment is reconciled with the new one, not duplicated.
- [ ] 5. (depends on 2) Update `tests/test_cwft_shepherd_verify_gate.py`
  `notify()` to set `MCTL_API_URL` in env — DoD: test passes unchanged
  otherwise.
- [ ] 6. (depends on 1-4) Add `tests/test_cwft_notify_incident_internal_url.py`
  (static and stubbed-shell checks listed in design section 4) and run it from
  `.github/workflows/validate-manifests.yml` in the step that runs
  `test_cwft_notify_telegram_deadline.py` — DoD: passes on the branch, fails
  if any `api.mctl.ai` URL, `optional: true`, missing guard or `exit 1` after a
  failed call is reintroduced.
- [ ] 7. If `platform-gitops/governance/public-endpoint-dependencies.yaml`
  exists on `main`, remove the eight `pending-migration` entries for
  `templates.notify-telegram.script.source` of these four templates — DoD:
  #3284 check green; otherwise PR body says the file has not landed.
- [ ] 8. PR body — DoD: contains the rendered `notify-telegram` env with the
  `MCTL_API_URL` entry for each template (T1), the grep output with each
  remaining hit classified, the exit-code choice (`exit 0` on failed call,
  `exit 1` on empty variable) with the Argo 3.7 reasoning, the statement that
  `allow-mctl-api-ingress`'s `argo-workflows` admit covers the path (no
  NetworkPolicy diff), and that `NO_PROXY` already lists `.svc.cluster.local`.
  Ends with the Claude Code attribution line.

## Tests

- [ ] T1. Render: `python3 -c 'import yaml,sys; [list(yaml.safe_load_all(open(f))) for f in sys.argv[1:]]' <four files>`
  succeeds and `validate-manifests.yml` is green; the PR shows each rendered
  env entry.
- [ ] T2. `grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)' <four files>`
  returns exactly the four `UI_URL="https://workflows.mctl.ai/..."` lines
  (class link-generation) and nothing in the incident or resolve blocks.
- [ ] T3. `tests/test_cwft_notify_incident_internal_url.py`: env ref shape,
  no public URL in the leg, guard present and first, empty var -> rc 1 with
  the guard line, stubbed `000` -> rc 0 with
  `ERROR: incident leg failed: http=000` and exactly one curl call to
  `${MCTL_API_URL}`, stubbed `201`/`200` -> `incident http=201` /
  `resolve http=200`.
- [ ] T4. `tests/test_cwft_shepherd_verify_gate.py` and
  `tests/test_cwft_notify_telegram_deadline.py` still pass.
- [ ] T5. `git diff --stat` shows no change under
  `platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml` or
  any NetworkPolicy.
- Post-merge (lead, not implementer): NetworkPolicy both ways and direct
  connect (no proxy), negative authorization 401/401/403 equal to the public
  path, no-public-fallback run with a nonexistent Service, real 2xx runs of
  each template, Cloudflare `curl/*` count on `/api/v1/incidents*` from ~280/day
  to 0, recorded on runbook row M5.

## Rollback

Revert the PR. The `https://api.mctl.ai` literals and the old
`-w '... http=%{http_code}'` logging return; nothing else changed (no
NetworkPolicy, secret or ConfigMap edits). Wait about 3 minutes for Argo CD to
sync the CWFTs before submitting a workflow, since templates are snapshotted at
submit. The lead confirms the rollback: the rendered template shows
`https://api.mctl.ai` again, one exit handler logs `incident http=201` or
`resolve http=200`, and the request appears on `api.mctl.ai` in Cloudflare.
