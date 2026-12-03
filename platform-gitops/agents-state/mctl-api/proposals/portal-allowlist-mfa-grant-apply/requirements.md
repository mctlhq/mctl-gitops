# Portal allowlist changes through an MFA grant, then cloudflare-apply

## Context

`docs/portal-allowlist.json` in mctlhq/mctl-api is the source of truth for which
tools server `api` exposes on the shared Cloudflare MCP portal. mctl-gitops
vendors that file byte-identical into
`infrastructure/cloudflare/portal/allowlists/api.json`. The portal changes only
when `cloudflare-apply.yml` is dispatched for root
`infrastructure/cloudflare/portal` and the `apply` job is approved.

The path today is four separate manual steps:

1. A pull request edits `docs/portal-allowlist.json`.
2. On merge to mctl-api `main`, `.github/workflows/portal-allowlist-dispatch.yml`
   dispatches `.github/workflows/portal-allowlist-vendor.yml` here. That
   workflow opens a pull request. A widening (an enabled tool that
   `baseline.json` does not already name) fails `validate-manifests` until a
   person edits the `api` entry of `baseline.json` in that pull request.
3. Merging the vendor pull request writes nothing to Cloudflare.
4. A person dispatches `cloudflare-apply.yml` by hand. Its header comment says
   the workflow is deliberately manual, so "this configuration is reviewed" and
   "this configuration is live" stay two decisions. The `plan` job is
   unprivileged. The `apply` job waits on the `cloudflare-apply` environment
   reviewer and refuses a plan that destroys resources unless `allow_destroy`
   is true.

`infrastructure/cloudflare/portal/allowlists/api.json` on main currently lists
123 tools, 83 enabled. The other 40 are `enabled: false`. This proposal does
not flip any of those 40.

`internal/mcp/portal_allowlist_test.go` (`TestPortalAllowlist_CoversEveryRegisteredTool`)
requires every registered tool to appear, with an explicit `enabled` and a
reason whose tool-specific part is at least 40 characters. A tool that
`internal/mcp/annotations_test.go` does not record as read-only may be enabled
only when `mutatingOnPortal` names it. That map is a reviewed Go change. There
is no `go generate` that inserts a missing tool.

Release grants (`POST /api/v1/release/grants`) are the MFA pattern to follow:
an admin creates a pending grant, the response carries `decide_url`, and a
fresh sign-in with a second factor is what decides it. A bearer token does not.
`mctl_propose_release_window` is the dispatch pattern to follow: after the
decision, mctl-api calls GitHub `workflow_dispatch` and returns the workflow
runs list URL. GitHub's dispatch response has no run id.

## User stories

- AS a platform admin I WANT one admin-only tool to propose a read-only portal
  allowlist change SO THAT I do not hand-edit the JSON, open the pull request,
  and then remember to start `cloudflare-apply` myself.
- AS the owner I WANT the MFA page to list every tool whose `enabled` flag
  changes SO THAT I approve that diff and not a count.
- AS the owner I WANT the MFA decision and the Cloudflare apply to stay two
  decisions SO THAT approving the intent does not approve the live plan.
- AS a reviewer I WANT a mutating tool to stay on the normal pull-request path
  plus `mutatingOnPortal` SO THAT a JSON edit cannot put a write tool on the
  shared portal.
- AS an operator I WANT the apply to run only after gitops `main` vendors the
  approved file, with the `api` baseline bumped when the enabled set widens,
  SO THAT the plan the environment reviewer sees is the approved change.

## Acceptance criteria (EARS)

### Who may call it

- WHEN `mctl_propose_allowlist_change` is called THE SYSTEM SHALL treat it as
  mutating (`readOnlyHint` false) and SHALL run it only for a platform admin
  who is not a CI principal.
- IF the caller is unauthenticated, not an admin, or a CI principal THEN THE
  SYSTEM SHALL refuse and SHALL open no pull request and create no grant.
- WHEN the caller sends `changes` and does not send `approval_id` THE SYSTEM
  SHALL treat the call as a new proposal.
- WHEN the caller sends `approval_id` and does not send `changes` THE SYSTEM
  SHALL read that grant and, when the ordering gate holds and nothing has
  been dispatched, dispatch it. THE SYSTEM SHALL NOT create a second grant.
- IF the caller sends both `changes` and `approval_id`, or sends neither,
  THEN THE SYSTEM SHALL refuse.

### What the change may contain

- WHEN the caller names a tool THE SYSTEM SHALL require `name`, `enabled`, and
  `reason` on that item. A missing `reason` SHALL NOT mean "keep the current
  reason".
- IF `changes` names one tool twice THEN THE SYSTEM SHALL refuse. The first
  item SHALL NOT be overwritten by a later one.

- WHEN the caller enables a tool THE SYSTEM SHALL allow it only when
  `recordedHints` in `internal/mcp/annotations_test.go` records that tool as
  read-only.
- IF the caller enables a tool that is not recorded read-only THEN THE SYSTEM
  SHALL refuse, including when `mutatingOnPortal` already names that tool.
  Enabling a mutating tool SHALL remain a normal pull request that adds the
  `mutatingOnPortal` entry and the JSON change together.
- IF the caller disables a tool that `mutatingOnPortal` names THEN THE SYSTEM
  SHALL refuse. The unchanged allowlist test treats a vouch for a disabled
  tool as stale, so that disable is a normal pull request that edits the map
  and the JSON together.
- WHEN the caller disables a tool that is recorded read-only THE SYSTEM SHALL
  allow it.
- IF a named tool is not registered, the diff is empty, `portal`, `server` or
  `default_disabled` would change, or a replacement reason would fail the
  existing reason floor (40 tool-specific characters, provenance sentence
  excluded) THEN THE SYSTEM SHALL refuse before opening a pull request.
- THE SYSTEM SHALL leave every tool the caller did not name byte-identical,
  including the 40 tools that are `enabled: false` on main today. This
  proposal's own implementation SHALL NOT flip any of those 40.

### Pull request

- WHEN the change is accepted THE SYSTEM SHALL open one pull request on
  `mctlhq/mctl-api` against `main` whose only file change is
  `docs/portal-allowlist.json`.
- WHEN the same admin repeats the same change against the same base file, and
  an open pull request plus a grant that is still pending or approved and not
  yet dispatched already exist for that change, THE SYSTEM SHALL return those.
- IF the earlier pull request is closed, or the earlier grant is rejected,
  expired, or already dispatched, THEN THE SYSTEM SHALL open a new pull
  request and create a new grant. A finished attempt SHALL NOT block another.

### MFA grant

- WHEN the pull request has been opened THE SYSTEM SHALL create one new grant
  type through `POST /api/v1/release/grants`, following the release-grant
  pattern: admin-only, pending, high risk, `decide_url` on the response, and
  a decision only from a fresh sign-in with a second factor.
- WHEN `grant_type` is absent THE SYSTEM SHALL keep today's release-artifact
  behaviour: body `{"repository", "version"}`, artifact resolution, and no
  Cloudflare dispatch.
- WHEN `grant_type` is `cloudflare-apply` THE SYSTEM SHALL accept only
  `pull_request_number`, and `repository` only when it is exactly
  `mctlhq/mctl-api`. Any other repository SHALL be refused with
  `release_grant_invalid_input`. THE SYSTEM SHALL NOT read a pull request from
  any other repository.
- THE SYSTEM SHALL read that pull request from GitHub, require it open against
  `main` with `docs/portal-allowlist.json` as its only change, and SHALL
  compute the file sha256 and the tool diff from the head bytes and the base
  bytes it read. THE SYSTEM SHALL store those bytes and that server-rendered
  diff. A body field carrying a diff, a sha256, or file bytes SHALL be refused.
- WHEN the grant route has rendered that diff THE SYSTEM SHALL apply the same
  rules as the tool, and SHALL refuse the grant if any fail: an enable is
  allowed only for a tool recorded read-only; a disable of a tool
  `mutatingOnPortal` names is refused; every changed tool is registered;
  `portal`, `server`, and `default_disabled` are unchanged; each new reason
  clears the existing reason floor; no tool name appears twice. A pull
  request opened by hand that enables a mutating tool SHALL NOT receive a
  grant.
- THE SYSTEM SHALL bind root to `infrastructure/cloudflare/portal` and
  `allow_destroy` to false. THE SYSTEM SHALL refuse any other root and SHALL
  refuse `allow_destroy: true`.
- IF a bearer token is presented to decide this grant THEN THE SYSTEM SHALL
  refuse, the same way a release grant refuses.
- WHEN the owner opens the decide page THE SYSTEM SHALL show the
  server-rendered diff: each changed tool's name, the old `enabled` value, the
  new `enabled` value, and the old and new reason. A count of enabled tools
  SHALL NOT be the only description of the change. The page SHALL render the
  diff stored from the bytes the server read, so a caller cannot pair a benign
  diff with a different file hash.

### Ordering, then dispatch

- WHEN the grant is approved AND `infrastructure/cloudflare/portal/allowlists/api.json`
  on mctl-gitops `main` is byte-identical to the stored file bytes AND
  `sources.json` for server `api` names a commit whose
  `docs/portal-allowlist.json` is those same bytes AND that gitops `main`
  still satisfies `scripts/validate-portal-allowlists.py` (so a widening has
  its scoped `baseline.json` bump for server `api` in the merged vendor pull
  request) THEN THE SYSTEM SHALL dispatch
  `.github/workflows/cloudflare-apply.yml` with `workflow_dispatch`, `ref`
  `main`, `root` `infrastructure/cloudflare/portal`, `allow_destroy` false,
  and `request_id` set to the approval id.
- IF a later commit on mctl-api `main` changes `docs/portal-allowlist.json`
  after those bytes were vendored (for example `go generate` inserting another
  disabled tool) THEN THE SYSTEM SHALL still dispatch. The apply reads gitops
  `main`, and that file is the approved bytes. Current mctl-api `main` is not
  a second byte gate.
- IF those bytes never land on gitops `main` (the vendor pull request was
  superseded) THEN THE SYSTEM SHALL NOT dispatch. That grant stays
  undispatched, and a new request is required. Applying a different file under
  the old grant is the outcome this gate refuses.
- IF the grant is approved while that gate does not hold THEN THE SYSTEM SHALL
  NOT dispatch, SHALL keep the approval, and SHALL dispatch later with no
  second MFA decision and no person starting the workflow once the gate holds.
- THE SYSTEM SHALL NOT dispatch for any other root, ref, or workflow.
- WHEN GitHub accepts the dispatch THE SYSTEM SHALL return
  `https://github.com/mctlhq/mctl-gitops/actions/workflows/cloudflare-apply.yml`
  and the `request_id`. THE SYSTEM SHALL NOT return a run id. Dispatch returns
  none.
- WHEN a specific run is needed THE SYSTEM SHALL find it only when the
  workflow input `request_id` equals the approval id, or the run name equals
  `cloudflare-apply infrastructure/cloudflare/portal <approval id>`. A name
  that merely contains the id, or an id that is a prefix of another, SHALL
  NOT match. THE SYSTEM SHALL NOT choose the newest run.
- IF a run with that `request_id` already exists THEN THE SYSTEM SHALL NOT
  dispatch a second time.
- IF GitHub refuses the dispatch THEN THE SYSTEM SHALL leave the approval
  intact so the same grant can be retried.
- WHILE the `apply` job runs THE SYSTEM SHALL still wait for the
  `cloudflare-apply` environment reviewer. The MFA grant SHALL NOT approve
  that environment.

### go generate and CI

- WHEN `go generate` runs THE SYSTEM SHALL insert each registered tool that is
  missing from `docs/portal-allowlist.json` as `enabled: false`, with a reason
  that already passes the existing reason floor, and SHALL NOT rewrite tools
  that are already listed.
- WHEN CI runs `.github/workflows/validate.yml` THE SYSTEM SHALL run that
  generate and fail the job on a diff of `docs/portal-allowlist.json` before
  `go test`.
- THE SYSTEM SHALL leave `TestPortalAllowlist_CoversEveryRegisteredTool`
  unchanged.
- WHEN `mctl_propose_allowlist_change` is registered THE SYSTEM SHALL add it
  to the allowlist as disabled, and SHALL NOT add it to `mutatingOnPortal`.

## Out of scope

- Flipping any of the 40 tools that are disabled on main today.
- Enabling `mctl_propose_allowlist_change` on the portal.
- Adding or removing `mutatingOnPortal` entries.
- Editing `mapping.json`, `catalogue.json`, prompts, or any server other than
  `api`.
- Changing Cloudflare tokens, the `cloudflare-apply` required reviewers, or
  the plan/apply split.
- Replacing `portal-allowlist-dispatch.yml` or `portal-allowlist-vendor.yml`.
- Merging the vendor pull request or clicking the environment approval. Both
  stay human decisions.
- Dispatching any workflow from this proposal's own pull request.

## Open questions

- The recheck that dispatches after the vendor pull request merges needs a
  home. This proposal puts it in mctl-api, on the approval path and on a
  bounded pass over approved-but-not-dispatched grants of this type only. It
  does not add a GitOps CronWorkflow.
- A widening vendor pull request still needs a person to edit the `api` entry
  of `baseline.json`. The tool does not push that file. Confirm that stays a
  human edit.
