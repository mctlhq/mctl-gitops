# Tasks: portal-allowlist-mfa-grant-apply

Scope: mctl-api owns the tool, the grant, the decide page, generate, and CI.
mctl-gitops owns the optional `request_id` input and `run-name` on
`cloudflare-apply.yml`, plus the header comment. No task dispatches a
workflow or merges a pull request.

- [ ] 1. Add `go generate` for `docs/portal-allowlist.json`.
  - A `//go:generate` in `internal/mcp` inserts each registered tool that is
    absent from the file as `enabled: false`, with a fixed reason whose
    tool-specific part is at least 40 characters.
  - Existing entries are not reordered, rewritten, or removed. The 40 tools
    that are disabled on main stay byte-identical.
  - Running it twice leaves the file unchanged.

  DoD: a fixture with one registered name missing gains that one disabled
  entry, and a second run has an empty diff.
- [ ] 2. (depends on 1) In `.github/workflows/validate.yml` job `test`, run
  `go generate` and `git diff --exit-code -- docs/portal-allowlist.json`
  before the `go build & test` step.

  DoD: a missing tool fails that step, and `go test` does not start. The
  step is green on a clean tree.
- [ ] 3. Register `mctl_propose_allowlist_change` (depends on 1).
  - `readOnlyHint` false, admin-only, not CI.
  - `recordedHints` records it read-only false.
  - The generated allowlist entry is `enabled: false`.
  - It is not added to `mutatingOnPortal`.
  - `internal/mcp/portal_allowlist_test.go` is not edited.
    `TestPortalAllowlist_CoversEveryRegisteredTool` still passes.

  DoD: the new tool is disabled in `docs/portal-allowlist.json`, absent from
  `mutatingOnPortal`, and the allowlist test passes unchanged.
- [ ] 4. (depends on 3) Implement the change checks and the mctl-api pull
  request.
  - Enable only a tool `recordedHints` marks read-only. Refuse enabling any
    other tool, including one already in `mutatingOnPortal`.
  - Refuse disabling a tool `mutatingOnPortal` names. Allow disabling a
    read-only tool.
  - Refuse an empty diff, an unregistered name, a change to `portal`,
    `server`, or `default_disabled`, and a reason that fails the existing
    floor.
  - Open one pull request against `mctl-api` `main` touching only
    `docs/portal-allowlist.json`. The same change against the same base
    returns that pull request.

  DoD: tests cover each refusal with no pull request opened, and one allowed
  read-only flip whose diff is that tool alone.
- [ ] 5. (depends on 4) Add grant type `cloudflare-apply` on
  `POST /api/v1/release/grants`.
  - Absent `grant_type` keeps the `repository` + `version` release path,
    including `DisallowUnknownFields` for that shape.
  - The new type stores the file sha256, the sorted diff, the pull request
    URL, root `infrastructure/cloudflare/portal`, and `allow_destroy: false`.
    Any other root or `allow_destroy: true` is refused. The artifact resolver
    is not called.
  - Response includes `decide_url`. A bearer token cannot decide the grant.
  - The release approval page renders every changed tool's name, old and new
    `enabled`, and old and new reason, from the stored diff.

  DoD: a release-grant test for `{repository, version}` still passes, and a
  page test shows two named flips rather than only a count.
- [ ] 6. (depends on 5) Dispatch `cloudflare-apply.yml` after the gate holds.
  - Gate: mctl-api `main`'s `docs/portal-allowlist.json` and mctl-gitops
    `main`'s `allowlists/api.json` are both byte-identical to the granted
    file, and `validate-portal-allowlists.py` would accept that gitops main
    (the scoped `api` baseline bump is already merged when the enabled set
    grew).
  - If the gate fails, keep the approval and do not dispatch.
  - A pass over approved-but-not-dispatched grants of this type retries later
    with no second MFA and no Actions click.
  - Dispatch inputs: `ref` `main`, `root` `infrastructure/cloudflare/portal`,
    `allow_destroy` false, `request_id` the approval id. No other workflow.
  - On success return `workflow_runs_url`
    `https://github.com/mctlhq/mctl-gitops/actions/workflows/cloudflare-apply.yml`
    and `request_id`. Do not return a run id.
  - Before dispatch, look for a run whose input or run name carries that
    `request_id`. If one exists, do not dispatch again. Never select by
    newest run.
  - A dispatch GitHub refuses returns the claim to approved.

  DoD: tests with a fake dispatcher and a fake git client cover gate-closed,
  gate-open, duplicate `request_id`, refused dispatch, and a lookup that
  ignores a newer run with a different id.
- [ ] 7. GitOps: optional `request_id` on `.github/workflows/cloudflare-apply.yml`.
  - Add input `request_id`, string, not required, default empty.
  - A non-empty value that fails `^[A-Za-z0-9._-]{1,80}$` fails the run
    before plan.
  - `run-name` is `cloudflare-apply <root>` when the input is empty and
    `cloudflare-apply <root> <request_id>` when it is set.
  - Rewrite the header comment. State that a person or mctl-api (after the
    MFA grant) may dispatch, that merge still does not apply, and that the
    MFA decision and the environment reviewer stay two decisions: the page
    approves the intended tool diff, the reviewer approves the live plan
    from the `plan` job. Keep the explanation of why `plan` is ungated and
    `apply` waits.
  - Leave `on: workflow_dispatch` as the only trigger. Leave the `apply` job
    on environment `cloudflare-apply`, `allow_destroy` defaulting to false,
    and the root check as they are.

  DoD: a hand dispatch with no `request_id` is still valid, and the file
  names no push or pull_request trigger.

## Tests

- [ ] T1. `go generate` inserts one missing tool as disabled and does not
  touch an already-disabled entry. Second run is a no-op.
- [ ] T2. Non-admin and CI callers are refused. No pull request, no grant.
- [ ] T3. Enabling a tool that is not recorded read-only is refused, including
  a tool already named in `mutatingOnPortal`.
- [ ] T4. Disabling a `mutatingOnPortal` tool is refused. Disabling a
  read-only tool is allowed.
- [ ] T5. The opened pull request changes only the named read-only tool.
  Every other entry, including the previously disabled ones, is unchanged.
- [ ] T6. `POST /api/v1/release/grants` without `grant_type` still resolves a
  release artifact. `grant_type: cloudflare-apply` does not, and rejects a
  different root and `allow_destroy: true`.
- [ ] T7. The decide page lists each flipped tool's name and both `enabled`
  values.
- [ ] T8. Dispatch is skipped while gitops `main` `allowlists/api.json`
  differs from the granted bytes, and runs once they match and the baseline
  check passes. Inputs are `main`, the portal root, `allow_destroy` false,
  and the approval id.
- [ ] T9. The success body has `workflow_runs_url` and `request_id` and no
  run id. A newer run with another id is not treated as this grant's run.
- [ ] T10. `TestPortalAllowlist_CoversEveryRegisteredTool` passes without an
  edit to that test.

## Rollback

1. Stop calling the recheck pass and stop honouring `grant_type:
   cloudflare-apply`. Existing release grants are unaffected.
2. Leave `request_id` on `cloudflare-apply.yml`; an empty input is the
   previous hand dispatch.
3. A disabled allowlist entry added by `go generate` can stay. It exposes
   nothing while `enabled` is false.
