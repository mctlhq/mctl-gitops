# Design: issue-3308-perf-agents-agent-exit-handler-incident

## Current state

All paths are in mctl-gitops; the clone is at `0053444` (the issue pins
`e69677c28`; line numbers below are re-read at `0053444` and match the issue).

Each of the four templates under
`platform-gitops/argo-workflows/cluster-templates/` sets `onExit: notify-telegram`
and defines a `notify-telegram` template that runs
`alpine:3.19` with `command: [sh]`, `activeDeadlineSeconds: 300`, an
egress-proxy init container, and a `script.source` that:

1. computes `FINGERPRINT`, `ICON`, `SUBJECT`, and
   `UI_URL="https://workflows.mctl.ai/workflows/argo-workflows/${WORKFLOW_NAME}"`;
2. runs the Telegram leg (`https://api.telegram.org/bot.../sendMessage`);
3. runs the incident leg, an `if/elif/else` on `WORKFLOW_STATUS` and
   `MCTL_TOKEN`, with two curl calls of the form
   `curl -s -o /dev/null -w 'incident http=%{http_code}\n' -X POST "https://api.mctl.ai/..."`;
4. ends in an unconditional `exit 0`.

| template | create call | resolve call | final `exit 0` | other branches |
| --- | --- | --- | --- | --- |
| `cwft-mctl-agents-implement.yaml` | 1533 | 1548 | 1555 | "Succeeded with no activity" skip (1538-1541) |
| `cwft-mctl-agents-investigate.yaml` | 1584 | 1594 | 1601 | none |
| `cwft-mctl-agents-run.yaml` | 1604 | 1614 | 1622 (comment "Non-zero curl exit shouldn't fail this onExit step") | none |
| `cwft-mctl-agents-shepherd.yaml` | 2000 | 2034 | 2041 | three skip branches (degraded, shepherd status, dry run) at 2004-2026 |

The env of each `notify-telegram` script already carries `HTTPS_PROXY`,
`HTTP_PROXY` (and lowercase) pointing at
`agent-egress-proxy.mctl-agents-egress.svc.cluster.local:3128`, and
`NO_PROXY`/`no_proxy` =
`.svc,.svc.cluster.local,.cluster.local,10.43.0.1,10.43.0.0/16,10.0.0.0/8,...`
(e.g. implement 1405-1416). `MCTL_TOKEN` comes from
`secretKeyRef mctl-agents-secrets/mctl-token, optional: true` (implement 1431).

`grep -nE 'https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)'` over the four files returns
12 hits: the 8 incident/resolve URLs above plus one `UI_URL` per file
(implement 1484, investigate 1533, run 1550, shepherd 1894), which is a
user-facing link (class link-generation) and stays.

The internal URL already exists:
`platform-gitops/argo-workflows/config/mctl-platform-config.yaml:34`,
`MCTL_API_URL: "http://mctl-api.mctl-api.svc.cluster.local:8080"`, ConfigMap
`mctl-platform-config` in `argo-workflows` (comment says
`wft-add-custom-domain` already calls mctl-api through it).
`cwft-global-workflow-completion-hook.yaml:98` already POSTs to
`http://mctl-api.mctl-api.svc.cluster.local:8080/.../argo-complete` from the
same namespace, which shows the path works today.

Network path: `allow-mctl-api-ingress`
(`platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml`, the
`kubernetes.io/metadata.name: argo-workflows` namespaceSelector, "Workflows call
back into mctl-api") admits the caller. The only NetworkPolicy in the
`argo-workflows` namespace (`platform-gitops/argo-workflows/config/networkpolicy.yaml`,
`allow-argo-workflows-ingress`) is ingress-only, so no gitops egress policy
blocks the call.

Argo Workflows: `platform-gitops/bootstrap/templates/core-infra/argo-workflows.yaml`
pins chart `0.47.5`, image tag `v3.7.14`. `workflowDefaults` there (lines
196-202) adds a workflow-level `hooks.exit` that runs
`global-workflow-completion-hook/notify-completion`, which sends
`{workflow_name, phase: {{workflow.status}}}` to mctl-api's `argo-complete`.

Tests that touch these scripts:
- `tests/test_cwft_shepherd_verify_gate.py` part 3 (`notify()`) runs the
  shepherd `notify-telegram` source under `sh` with stubbed `curl`/`apk`, with
  `MCTL_TOKEN` popped and **no `MCTL_API_URL`**, and asserts
  `r.returncode == 0`. Its curl stub prints `http=200` regardless of `-w`.
  Run by `validate-manifests.yml` step "Unit-test the shepherd's verify and
  Telegram gates" (line 973).
- `tests/test_cwft_notify_telegram_deadline.py` (deadline only, unaffected).
- `tests/test_agent_credential_delivery.py` / the inventory
  `platform-gitops/governance/agent-credential-delivery.yaml` cover
  `secretKeyRef` entries only; a `configMapKeyRef` is not a credential and
  needs no inventory row.

The governance allowlist `platform-gitops/governance/public-endpoint-dependencies.yaml`
(#3284/#3305) is not present at `0053444` (directory holds only
`agent-credential-delivery.yaml`, `control-plane-failure-paths.yaml`,
`policy-checkpoint-coverage.yaml`).

Deployed state checked:
- `mctl_get_service_config(team=mctl-api, service=mctl-api)`: error
  "service not found". mctl-api is a platform bootstrap app, not a tenant
  catalogue service, so this tool cannot observe it. Not treated as absent;
  the Service DNS name is taken from gitops (`mctl-platform-config.yaml:34`,
  `cwft-global-workflow-completion-hook.yaml:98`).
- `platform-gitops/bootstrap/templates/core-infra/argo-workflows.yaml`:
  Argo Workflows `v3.7.14`, global `hooks.exit` present.
- `platform-gitops/argo-workflows/config/mctl-platform-config.yaml`: key
  `MCTL_API_URL` present, internal value.
- Live ConfigMap contents, live NetworkPolicies, and Argo controller behaviour
  were not observed (read-only run, no cluster access); see Open questions.

## Proposed solution

One PR in mctl-gitops touching the four CWFTs, one existing test and one new
test (plus the allowlist file if it has landed).

### 1. Env entry (each of the four `notify-telegram` templates)

Insert after the `MCTL_TOKEN` entry:

```yaml
          # Internal transport only: the in-cluster mctl-api Service
          # (#3279 row M5). The public api.mctl.ai hostname must not come
          # back here, or in the script, as a fallback. Not optional: a
          # missing ConfigMap or key stops the pod instead of running empty.
          - name: MCTL_API_URL
            valueFrom:
              configMapKeyRef:
                name: mctl-platform-config
                key: MCTL_API_URL
```

### 2. Script (each template), after the Telegram leg

```sh
          # Incident leg ... (existing comment)
          if [ -z "${MCTL_API_URL:-}" ]; then
            echo "ERROR: MCTL_API_URL is empty; incident leg not run" >&2
            exit 1
          fi
          if { [ "$WORKFLOW_STATUS" = "Failed" ] || ...; } && [ -n "$MCTL_TOKEN" ]; then
            ...
            code=$(curl -s -o /dev/null -w '%{http_code}' \
              -X POST "${MCTL_API_URL}/api/v1/incidents" \
              -H "Content-Type: application/json" \
              -H "Authorization: Bearer ${MCTL_TOKEN}" \
              -d "$BODY")
            case "$code" in
              2??) echo "incident http=$code" ;;
              *)   echo "ERROR: incident leg failed: http=$code" >&2 ;;
            esac
          ...
          elif [ "$WORKFLOW_STATUS" = "Succeeded" ] && [ -n "$MCTL_TOKEN" ]; then
            ...
            code=$(curl -s -o /dev/null -w '%{http_code}' \
              -X POST "${MCTL_API_URL}/api/v1/incidents/resolve-by-fingerprint" ...)
            case "$code" in
              2??) echo "resolve http=$code" ;;
              *)   echo "ERROR: incident leg failed: http=$code" >&2 ;;
            esac
          ...
          fi
          # A failed call is logged above and never retried against another
          # host; exit 0 keeps a Succeeded run Succeeded (see PR body).
          exit 0
```

Notes:
- `$code` is empty-safe: curl prints `000` on connection failure, which falls
  into `*)`. An empty `$code` (curl absent) also falls into `*)`.
- `set +e` at the script top stays, so a non-zero curl exit cannot abort the
  script before the `case`.
- No `--retry`, no second URL, no `${MCTL_API_URL:-https://...}` default.
- `-k` is not introduced (runbook precondition).
- All skip branches and their `echo` lines are unchanged; the shepherd's three
  skip branches and implement's no-activity branch keep their order.

### 3. Exit-code decision (issue Change step 3)

In Argo Workflows 3.x the controller (`workflow/controller/operator.go`,
`operate()`), once the exit handler node is fulfilled, marks a workflow whose
main body Succeeded as **Failed** (or Error) when the onExit node
Failed/Errored ("if main workflow succeeded, but the exit node was
unsuccessful, the workflow is now considered unsuccessful"). That behaviour is
present in 3.7.x (deployed `v3.7.14`). Consequences of `exit 1` on a failed
call:
- the workflow phase becomes Failed;
- the `argo-complete` event (sent by the global `hooks.exit` with
  `{{workflow.status}}`, if it runs for these workflows) and any Temporal
  poll of the phase would report Failed, so DevLoop would treat a finished
  implement/investigate as failed;
- run/shepherd failures would themselves feed the incident pipeline, creating
  a loop where an mctl-api outage generates more incidents against mctl-api.

Therefore: **a failed call keeps `exit 0`** and relies on the `ERROR:` line.
The empty-variable guard keeps `exit 1`, as the issue requires: it is a
deployment misconfiguration (the same class as the non-optional
`configMapKeyRef` failing pod start), and it must be loud. The PR body states
this choice and reasoning. The implementer must not claim live verification
of the controller behaviour; the post-merge T4 run (lead) observes it.

### 4. Tests

- Update `tests/test_cwft_shepherd_verify_gate.py` `notify()` to set
  `MCTL_API_URL="http://mctl-api.invalid:8080"` in `env` (existing assertions
  unchanged; with `MCTL_TOKEN` popped no curl is made to it).
- New `tests/test_cwft_notify_incident_internal_url.py`, wired into the
  existing `validate-manifests.yml` step next to
  `test_cwft_notify_telegram_deadline.py`. For each of the four files it parses
  the YAML and asserts on `notify-telegram`:
  - env has `MCTL_API_URL` with `valueFrom.configMapKeyRef` name
    `mctl-platform-config`, key `MCTL_API_URL`, and no `optional` key;
  - `script.source` has no match for `https?://[a-z0-9.-]*\.mctl\.(ai|me|ru)/api/`
    and no `api.mctl.ai`;
  - both endpoints appear only as `${MCTL_API_URL}/api/v1/incidents` and
    `${MCTL_API_URL}/api/v1/incidents/resolve-by-fingerprint`;
  - the empty guard text is present and precedes the first incident `curl`;
  - no `--retry` and no `-k`/`--insecure` in the source;
  - behaviour, run with `sh` and stubbed `apk`/`curl` (pattern from
    `test_cwft_shepherd_verify_gate.py` `stubs()`): empty `MCTL_API_URL` ->
    rc 1 and stderr has the guard line; `WORKFLOW_STATUS=Failed`, token set,
    curl stub printing `000` -> rc 0, stderr has
    `ERROR: incident leg failed: http=000`, curl invoked once, URL argument
    starts with `$MCTL_API_URL`; stub printing `201` -> stdout
    `incident http=201`. Shepherd needs `/onexit` inputs relocated like the
    existing test; implement needs `activity=yes` to reach the resolve call.

### 5. Allowlist (conditional)

If `platform-gitops/governance/public-endpoint-dependencies.yaml` exists on
`main` when the PR is opened, delete the eight `pending-migration` entries
(variable `templates.notify-telegram.script.source`, destinations
`https://api.mctl.ai/api/v1/incidents` and `.../resolve-by-fingerprint`, one
pair per template) and keep the #3284 check green. Otherwise skip and note it
in the PR.

## Alternatives

- **Hard-code `http://mctl-api.mctl-api.svc.cluster.local:8080` in the four
  scripts** (as `cwft-global-workflow-completion-hook.yaml` does). Dropped: the
  runbook convention puts the value in gitops config (`mctl-platform-config`)
  so one edit repoints all callers, and the issue asks for the ConfigMap ref.
- **`${MCTL_API_URL:-https://api.mctl.ai}` default / retry on the public
  host after an internal failure.** Dropped: violates the "no public fallback"
  property (T4) and would hide internal-path breakage behind the edge.
- **`exit 1` on a failed call.** Dropped: Argo 3.7 turns a Succeeded workflow
  into Failed when its exit handler fails, which DevLoop/mctl-api would read as
  a failed run (see section 3).
- **`configMapKeyRef` with `optional: true`.** Dropped: a missing key would run
  with an empty value; the issue requires pod start to fail.

## Platform impact

- **Migration/compat:** no data migration. Takes effect for workflows
  submitted after Argo CD syncs the CWFTs (~3 min); in-flight workflows keep
  their snapshotted template.
- **Traffic:** about 280 requests/day leave the Cloudflare edge; they now hit
  the mctl-api Service directly over plaintext HTTP inside the cluster (owner
  decision 2026-12-06, runbook section 2). `NO_PROXY` already contains
  `.svc.cluster.local`, so curl bypasses the egress proxy.
- **Resources:** none.
- **Risk: ConfigMap missing/renamed** -> notify-telegram pod fails to start,
  the onExit node errors and the workflow is marked Failed/Error. Mitigation:
  `mctl-platform-config` is already a dependency of `wft-add-custom-domain`;
  new static test pins the name/key.
- **Risk: ConfigMap value set to `""`** -> guard exits 1, every agent workflow
  is marked Failed. Intended loud failure; Open question asks the reviewer to
  confirm.
- **Risk: mctl-api unreachable internally** -> incidents/resolves lost, but
  visibly (`ERROR: incident leg failed: http=000` in Loki), workflow phase
  unchanged. Same loss as today, now visible.
- **Risk: authz differences between public and internal path** (Traefik
  middleware). Covered by the lead's T3 negative-authorization check post
  merge; the runbook records no edge control on `api` that the internal path
  bypasses.
- **Rollback:** revert the PR (see tasks.md).
