# Agent exit-handler incident calls use the internal mctl-api Service (#3279 PR A, row M5)

## Context

Four agent ClusterWorkflowTemplates (`cwft-mctl-agents-implement`,
`-investigate`, `-run`, `-shepherd`) run a `notify-telegram` onExit script that
posts to mctl-api at the hard-coded public URL `https://api.mctl.ai`:
`POST /api/v1/incidents` when the run Failed/Errored, and
`POST /api/v1/incidents/resolve-by-fingerprint` when it Succeeded. Every call
goes pod -> Cloudflare -> Hetzner LB -> Traefik -> mctl-api, although caller
and target share the cluster. That costs latency, ties incident reporting to
the edge (and to Cloudflare Traffic Manager steering, #3144), and produces
about 280 edge requests a day (runbook baseline: 1,972 resolve + 3 create in a
week). The in-cluster address already exists as `MCTL_API_URL` in ConfigMap
`mctl-platform-config` (`argo-workflows` namespace).

Today the leg can never fail visibly: `curl -s` with only
`-w '... http=%{http_code}'` and an unconditional `exit 0`, so a refused
connection logs `http=000` and the step is green. This proposal moves the
eight calls to `${MCTL_API_URL}`, adds no public fallback, and makes a failed
call visible as an `ERROR:` log line. It is row M5 of
`docs/runbooks/in-cluster-service-discovery.md`, "migrate in PR A".

## User stories

- AS a platform operator I WANT agent incident reports to reach mctl-api over
  the cluster network SO THAT incident create/resolve keeps working when the
  Cloudflare edge is slow, steered or down.
- AS an on-call engineer I WANT a failed incident call to log an explicit
  `ERROR:` line SO THAT a silently lost incident or resolve is discoverable in
  Loki instead of hiding behind `http=000`.
- AS a platform owner I WANT the public hostname never to come back as a
  fallback SO THAT the edge-independence migration (#3279) cannot regress
  silently.
- AS a DevLoop consumer I WANT a Succeeded agent run to stay Succeeded when
  only the incident leg failed SO THAT Temporal/mctl-api do not treat finished
  work as failed.

## Acceptance criteria (EARS)

- WHEN any of the four `notify-telegram` templates is rendered THE SYSTEM SHALL
  expose an env var `MCTL_API_URL` sourced from
  `configMapKeyRef: {name: mctl-platform-config, key: MCTL_API_URL}` with no
  `optional` field.
- IF ConfigMap `mctl-platform-config` or its key `MCTL_API_URL` is missing
  THEN THE SYSTEM SHALL fail to start the `notify-telegram` pod rather than run
  it with an empty value.
- WHEN the incident leg posts an incident or resolves by fingerprint THE SYSTEM
  SHALL use `${MCTL_API_URL}/api/v1/incidents` or
  `${MCTL_API_URL}/api/v1/incidents/resolve-by-fingerprint` and no other base
  URL.
- WHILE the change is in place THE SYSTEM SHALL contain no `api.mctl.ai`
  literal (and no other public `*.mctl.(ai|me|ru)` URL) in the incident or
  resolve blocks of the four templates.
- IF `MCTL_API_URL` is empty when the incident leg starts THEN THE SYSTEM SHALL
  print `ERROR: MCTL_API_URL is empty; incident leg not run` to stderr and exit
  with status 1.
- IF an incident or resolve call returns a status outside 2xx, `000`
  included, THEN THE SYSTEM SHALL print
  `ERROR: incident leg failed: http=<code>` to stderr, SHALL NOT retry against
  any other host, and SHALL still exit 0.
- WHEN an incident or resolve call returns 2xx THE SYSTEM SHALL print
  `incident http=<code>` or `resolve http=<code>` (the existing log shape).
- WHILE a workflow's entrypoint Succeeded THE SYSTEM SHALL NOT turn it into a
  Failed workflow because an incident/resolve call failed.
- WHEN the change is rendered THE SYSTEM SHALL leave the Telegram leg
  (`api.telegram.org`), `MCTL_TOKEN` and its `secretKeyRef`, the egress proxy
  env (`HTTPS_PROXY`/`NO_PROXY`) and every NetworkPolicy unchanged.
- WHEN `validate-manifests.yml` runs on the PR THE SYSTEM SHALL pass, including
  `tests/test_cwft_shepherd_verify_gate.py` and a new static test pinning the
  properties above.

## Out of scope

- NetworkPolicy changes: `allow-mctl-api-ingress`
  (`platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`)
  already admits namespace `argo-workflows`; narrowing it is out of scope.
- The Telegram leg and the user-facing `UI_URL`
  (`https://workflows.mctl.ai/...`, link-generation, stays).
- `MCTL_TOKEN`, its secret, and any authentication change.
- Rows M2, M3, M4 (usage collector, `usage_ledger.py` refusing non-https with a
  token) and M6, tracked in #3279 task 10.
- Any runtime check (pod exec, port-forward, live request): those are the
  lead's post-merge verification (T2-T4, real runs, Cloudflare count, R).
- The other three `notify-telegram` templates outside these four files (the
  deadline test knows "at least seven"); they do not call mctl-api's incident
  endpoints through `api.mctl.ai` per the runbook row.

## Open questions

- Empty-URL guard placement. The issue places the guard unconditionally after
  the Telegram leg with `exit 1`. That also fires on runs that would have
  skipped the incident leg (e.g. no `MCTL_TOKEN`, `Running`/unknown status, or
  implement's "Succeeded with no activity"). Since the ConfigMap ref is
  non-optional, the value can only be empty if the ConfigMap itself holds
  `""`, so the proposal follows the issue literally. Reviewer may prefer to
  gate the guard on "a call is about to be made".
- An empty `MCTL_API_URL` makes the onExit node fail, which in Argo 3.7 marks
  an otherwise Succeeded workflow Failed (see design). The issue asks for this
  explicitly for the misconfiguration case and accepts the same outcome for a
  missing ConfigMap key; recorded so the reviewer confirms it is intended.
- Whether the global `hooks.exit` (`global-workflow-completion-hook`, the
  `argo-complete` sender) runs at all for workflows that also set
  `spec.onExit` could not be verified from the repository; it does not change
  the chosen exit code (see design, "Exit-code decision").
- The allowlist `platform-gitops/governance/public-endpoint-dependencies.yaml`
  (#3284 / #3305) does not exist on the clone's `main` (`0053444`). The entry
  removal task applies only if it has landed when the PR is opened.
