# Design: portal-allowlist-mfa-grant-apply

## Current state

mctl-api, on `main`:

- `docs/portal-allowlist.json` is the file the portal mapping is applied from.
  Its `$comment` states the `mutatingOnPortal` rule.
- `internal/mcp/portal_allowlist_test.go` enforces that rule.
  `TestPortalAllowlist_CoversEveryRegisteredTool` compares the file with the
  tools `NewServer(...).NewMCPServer().ListTools()` returns. Every entry needs
  an explicit `enabled`. `specificReason` strips the provenance sentence and
  the remainder must be at least `minReasonLen` (40). An enabled tool that is
  not recorded read-only must be a key of `mutatingOnPortal`. A key of that
  map that is missing, disabled, or actually read-only fails the test. This
  proposal does not change that test.
- `internal/mcp/annotations_test.go` holds `recordedHints`. The allowlist test
  reads `recordedHints[name].readOnly` from there.
- `.github/workflows/portal-allowlist-dispatch.yml` runs on a push to `main`
  that touches `docs/portal-allowlist.json`, and on `workflow_dispatch`. The
  job is skipped off `main`. It base64-encodes the file and dispatches
  `portal-allowlist-vendor.yml` in mctl-gitops (`server=api`). It does not
  talk to Cloudflare.
- `.github/workflows/validate.yml` job `test` runs `go build` and `go test`
  with no generate step in front.
- `POST /api/v1/release/grants` (`internal/api/handlers_release_grants.go`)
  accepts only `{"repository", "version"}`, resolves the release artifact, and
  stores a pending approval. The response includes `decide_url` when the
  release approval page is configured. A bearer token cannot decide it. The
  route is dark unless `RELEASE_GRANTS_ENABLED` is set.
- `internal/api/release_approval_page.go` is the MFA page for that grant.
- `POST /api/v1/release/windows/{approval_id}/execute`
  (`internal/api/handlers_release_window_execute.go`) is the dispatch
  precedent. It claims the approval, calls
  `WorkflowDispatcher.Dispatch(ctx, owner, repo, workflow, ref, inputs)`, and
  on success returns `workflow_runs_url` plus the sentence that GitHub does
  not give a run id. A refused dispatch puts the claim back so the same
  approval can be retried. `internal/ghactions` returns an error only.

mctl-gitops, on `main`:

- `infrastructure/cloudflare/portal/allowlists/api.json` is the vendored copy.
  `sources.json` records `mctlhq/mctl-api` and the sha the content was read at.
  `baseline.json` server `api` records `tools_total` 123, `tools_enabled` 83,
  and the sorted `enabled_tools` list. The file contains 40 `"enabled": false`
  entries. Those 40 stay as they are.
- `.github/workflows/portal-allowlist-vendor.yml` writes `<server>.json` and
  `sources.json`, runs `scripts/validate-portal-allowlists.py --widening-ok`,
  and opens a pull request. It does not edit `baseline.json`. A widening is
  called out in the pull request body. `validate-manifests` then fails until
  a person updates that server's `enabled_tools` and `tools_enabled` in the
  same pull request. A file that only adds `enabled: false` entries does not
  widen (`scripts/validate-portal-allowlists.py`: only enabled tools count).
- `.github/workflows/cloudflare-apply.yml` is `workflow_dispatch` only. Inputs
  are `root` (required string) and `allow_destroy` (boolean, default false).
  There is no `run-name` and no `request_id`. The header comment (lines 1–20)
  says the workflow is deliberately manual: merging a pull request does not
  change Cloudflare, a human picks a root and dispatches, and that split keeps
  "reviewed" and "live" as two decisions. `plan` has no environment and uses
  read credentials. `apply` needs `plan`, requires `github.ref ==
  refs/heads/main`, and uses environment `cloudflare-apply` (deployment branch
  policy `main`, required reviewer). A plan that destroys resources fails
  unless `allow_destroy` is true. Concurrency is `cloudflare-apply-${{ inputs.root }}`.

Search before writing this proposal: no draft directory, open pull request, or
branch for this flow. `issue-300-portal-allowlist-apply-sh-has-no-check-m` is
`status: merged` and specifies `portal-allowlist-apply.sh --check`. It is a
different change and is not edited. No `spec.md` exists for this slug.

## Proposed solution

### Tool

Add `mctl_propose_allowlist_change` next to `mctl_propose_release_window`
(`internal/mcp/release_window.go`). Admin-only, mutating, not idempotent, not
destructive. Arguments:

- `changes`: a list of `{name, enabled, reason}`. `enabled` is required on
  every item so a missing key cannot mean false.
- `approval_id`: optional. Set alone, it reads that grant and, when the gate
  below holds and nothing has been dispatched, runs the dispatch. It does not
  create a second grant.

The handler checks the caller, builds the next `docs/portal-allowlist.json`
from `main`, and refuses unless every change is a read-only enable or a
read-only disable as the requirements state. It then opens the mctl-api pull
request (one file, base `main`) and creates the grant. The first response
carries `decide_url`, `pr_url`, and `approval_id`. It does not carry a run id.

The new tool is registered with `readOnly: false` in `recordedHints`. `go
generate` inserts it into `docs/portal-allowlist.json` as disabled. It is not
added to `mutatingOnPortal`, so the unchanged test keeps it off the portal.

### Grant type on the release-grant route

Extend `POST /api/v1/release/grants` with a grant type. Decode twice:

- No `grant_type`, or `grant_type` omitted: today's body, today's artifact
  resolver, today's audit. `DisallowUnknownFields` still applies to that
  shape.
- `grant_type: "cloudflare-apply"`: do not call the artifact resolver. The
  body is the bound diff, the sha256 of the exact file bytes, the mctl-api
  pull request URL, and the pinned dispatch parameters. Any `root` other than
  `infrastructure/cloudflare/portal`, or `allow_destroy: true`, is
  `release_grant_invalid_input`. Unknown `grant_type` values are refused.

The grant is stored on the same action-approval record the release grant uses,
with its own action kind so a release-artifact row cannot be executed as an
apply. The decide page is the existing release approval page, branched on
that kind, with the same fresh sign-in and second factor. The page renders
one block per changed tool:

```text
mctl_get_example
  enabled: false -> true
  reason:  <old>
         -> <new>
```

Tools that did not change are omitted. The page reads the diff stored on the
grant, not a fresh copy of the branch, so a later push cannot change what was
approved.

### Why dispatch-on-approval keeps the two decisions

`cloudflare-apply.yml` is manual on purpose. The header says a human dispatch
is what keeps "this configuration is reviewed" and "this configuration is
live" apart, and that the plan must exist before anyone approves it. A single
gated job would approve an intention. Drift that arrived between merge and
dispatch would otherwise be applied without being seen.

Dispatching that same workflow when the MFA grant is approved does not merge
those decisions. It moves only the act of starting the run.

- The MFA page approves the intent: the named tools and the `enabled` values
  the owner asked for. It grants nothing at Cloudflare. It does not satisfy
  the `cloudflare-apply` environment.
- The `plan` job still runs first, with read-only credentials and no
  environment, and publishes the OpenTofu plan of `main` at dispatch time.
- The `apply` job still waits for the environment reviewer. That person
  approves the live plan, including anything that drifted after the MFA
  decision. `allow_destroy` stays false, so a plan that deletes resources
  fails before apply.
- The workflow stays `workflow_dispatch` only. A merge of the vendor pull
  request still does not start it. A person can still dispatch by hand, with
  `request_id` left empty.

The header comment is rewritten to say that, and to say a dispatch may be
started by a person or by mctl-api after this grant. The comment keeps the
reason the two jobs are split. It does not say the workflow is manual-only
anymore, because that sentence would be false once mctl-api can start it.

### Ordering gate

`cloudflare-apply` checks out the ref it was dispatched on, and the job `if`
plus the environment branch policy force that ref to be `main`. A dispatch
before the vendor pull request merges would plan the previous allowlist, and
the environment reviewer would be asked to approve the wrong plan.

The dispatcher reads these from GitHub and proceeds only when all of them
hold:

1. `docs/portal-allowlist.json` on mctl-api `main` is byte-identical to the
   file the grant bound (the owner pull request has merged, which is what
   fires `portal-allowlist-dispatch.yml`).
2. `infrastructure/cloudflare/portal/allowlists/api.json` on mctl-gitops
   `main` is byte-identical to that same document (the vendor pull request
   has merged).
3. `scripts/validate-portal-allowlists.py` would accept that main. For a
   widening, that is true only after the scoped `baseline.json` bump: server
   `api`'s `enabled_tools` names every enabled tool and `tools_enabled`
   matches that list. Other servers' baseline entries are not part of the
   change. A narrowing does not need a baseline edit, which is the rule the
   validator already has.

Until then the grant stays approved and undispatched. The approval handler
tries once. A pass inside mctl-api retries approved-but-not-dispatched grants
of this type only, claims one grant, and dispatches. There is no GitOps
CronWorkflow and no second MFA. The vendor workflow is unchanged and still
does not push `baseline.json`.

### Dispatch and correlation

On a held gate the server calls `WorkflowDispatcher.Dispatch` for
`mctlhq/mctl-gitops`, workflow `cloudflare-apply.yml`, ref `main`, inputs:

| input | value |
| --- | --- |
| `root` | `infrastructure/cloudflare/portal` |
| `allow_destroy` | `false` |
| `request_id` | the approval id |

`request_id` is a new optional string input. Empty means a hand dispatch and
is valid. A non-empty value must match `^[A-Za-z0-9._-]{1,80}$` or the
workflow fails before plan. `run-name` is `cloudflare-apply <root>` when the
input is empty and `cloudflare-apply <root> <request_id>` when it is set.

The dispatch HTTP call returns no run id. The tool's dispatched response
therefore returns:

- `workflow_runs_url`: `https://github.com/mctlhq/mctl-gitops/actions/workflows/cloudflare-apply.yml`
- `request_id`
- no run id field, and no run URL

A later lookup lists runs of that workflow and keeps the one whose dispatch
inputs `request_id` equals the approval id, or whose run name contains that
id. It never sorts by `created_at` and takes the first. If the lookup finds a
run already carrying that id, it does not dispatch again. Two applies of this
root share one concurrency group; the id is what tells them apart.

A dispatch GitHub did not accept returns the claim to approved. A timeout
after GitHub may have accepted it is resolved by the same lookup: if the run
is there, settle as dispatched; if it is not, retry the dispatch once the
lookup is sure.

## Rejected alternatives

- Reusing the release-artifact body (`repository` + `version`) for this grant.
  That binds an apply to an image digest and would let a portal change look
  like a release. The new type is a separate decode on the same route.
- Dispatching from the MFA approval handler with no look at gitops `main`.
  The plan would be whatever `main` happens to contain.
- Treating the newest `cloudflare-apply` run as the one this grant started.
  Hand dispatches and a second root's runs make that the wrong run.
- Letting this tool edit `mutatingOnPortal` or enable a tool that is not
  recorded read-only. The test's point is that those decisions are reviewed
  Go, not a JSON edit.
- Starting `cloudflare-apply` from `push`. That is the collapse the header
  comment exists to prevent.
- Having the tool write `baseline.json` itself. The bump is the reviewed
  record that a widening was intended, and `validate-manifests` already blocks
  the vendor pull request until a person makes it.

## Risks

- Approving the MFA grant long before the vendor pull request merges leaves an
  approved grant sitting undispatched. The recheck pass is what starts the
  run later. If that pass is down, the apply does not start; the environment
  is not approved in its place, and a person can still dispatch by hand.
- A `request_id` that collides with another grant would suppress a second
  dispatch. Approval ids are the id, so a collision is a repeated grant, which
  is the idempotency we want.
- `go generate` could rewrite the file and trip the reason floor. It only
  inserts missing names, with a fixed reason that already clears 40
  tool-specific characters, and CI fails on a diff before tests.
