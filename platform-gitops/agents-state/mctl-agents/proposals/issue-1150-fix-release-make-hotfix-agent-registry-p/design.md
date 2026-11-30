# Design: issue-1150-fix-release-make-hotfix-agent-registry-p

## Basis and dependencies

- mctl-agents `cbecc0678ff55f86e5baf3c9846967cebcdb2e49`. mctl-api `bd3dd7ea0a235097cec8bcb7e6932abfa9a3b80c` (local checkout, read only; the deployed version was not checked).
- Contracts: ADR 007 (definition, version, release) is the one extended: publish and promote stay as they are. ADR 025 (review receipts) is unrelated; "publication record" here is not an ADR 025 receipt. ADR 006, 010, 011-*, 021, `orchestrator/implementation_completion.py`, the WorkItem/Execution lifecycle and the review gates: no change. DevLoop replay safety (#1007, patch markers): no workflow code is touched.
- Siblings #1151 and #1153: code dependency none; shared files none; `.status.yaml` and result fields none; workflow patch points none. Recommended serial order is #1154, #1153 slice 1, #1151 slice 1, this slice; this slice is code-independent and may move earlier. Their runtime changes still reach agent runs only through an image rollout and a registry publication/promotion.

| In flight | Coordination rule |
|---|---|
| mctl-agents#990 (open; edits `tools/publish_agent_release.py`, `release-please.yml`, `tests/test_promotion_requires_binding.py`) | Same files: whichever lands second rebases. An agent it adds to `UNBOUND_AGENTS` is recorded as `refused_unbound` (R9). |
| #992 (draft; `dev_loop.py`, replay fixtures), #1027 (draft; `run_implementer.py`) | no overlap |
| #1154 (accepted, implementer running at amendment time) | no overlap; re-read shared files on current main |
| #986 | its PR is #990, rule above |
| #905 (ADR 025), #1135 (merged, unreleased) | no file overlap expected; not read |
| #997, #994, #679, #156, #1132 | not read |
| mctlhq/.github#421, #424, #437 | not read; no new epic |

## Current state

- `release-please.yml`: `binding-gate` checks bindings; the `release-please` job feeds `.github/release/hold.json` (via `check_hold.py`) into `skip-github-release`. Every shipping step, including "Refresh agent registry", needs `release_created == 'true'`. That step exchanges OIDC for Vault role `mctl-agents-release` and runs the publisher **from the checkout of the tag**.
- `tools/publish_agent_release.py` reads manifests and prompts from the tag, gates promotion on the gitops binding, POSTs a version without `image_digest`, treats 409 as success without comparing the row, POSTs the promotion without `reason`, and never reads back.
- The publisher principal is POST-only: `registryPublisherRouteAllowed` rejects every other method, and its comment states it "has no read access to the registry at all" (mctl-api `internal/api/handlers_agent_registry_publisher.go:36-53,77`). `ListAgentVersions` and `ResolveAgentRelease` also require an admin (`handlers_agent_registry.go:191,270`). So 409 comparison, expected-current and resolve read-back are impossible today; adding them would turn every release red.
- `PromoteRelease` to the already active version is a no-op that writes no promotion row (`internal/agentregistry/store.go`), so a `reason` is stored only when the active version changes.
- Why 1.117.5 skipped the registry: it was cut by hand under the HOLD, so `release_created` was never true for it; the image was deployed through mctl-gitops directly; nothing else calls the publisher.
- Observed with read-only GitHub calls on 2026-11-30: tags 1.117.1 to 1.117.5 are not ancestors of main; the releases inspected (1.117.1, 1.117.4, 1.117.5) exist, are authored by a human and have no assets; the release-please release 1.117.0 is authored by `mctl-agents[bot]`; releases are not immutable; there is no 1.118.0 release. So **the existence of a GitHub Release is no evidence of registry publication**.
- Registry rows and live resolve values were not observed.

## Proposed solution (slice 1)

### 1. Publisher tool

- `Outcome` gains a `row` field (`created` or `preexisting_unverified`) whose default is `None`, meaning not observed, so existing three-argument constructions keep working. Only the literal `created` satisfies R9; a missed argument can never read as `created`.
- The record path comes from the environment variable `REGISTRY_RECEIPT_PATH`, **not a CLI flag**: the workflow comes from `main` but runs the tool of the tag, and an older tool would fail on an unknown flag and turn the release red. An older tool ignores the variable.
- A record is written only for a full, successful, non-dry run. A write error is a warning.
- Promotion payload gains `reason`. A `_redact()` helper removes the token value and `Bearer \S+` from every error detail (HTTP bodies and `repr(exc)`) before truncation and reporting.
- No new request, no GET, no new mode.

### 2. `release-please.yml`

Same job, same gating. `::add-mask::` for the JWT and the Vault token. The
refresh step gets `REGISTRY_RECEIPT_PATH: ${{ runner.temp }}/agent-registry-receipt.json`.
A new step directly after it (`if: release_created == 'true'`, default success
condition, `continue-on-error: true`, `GH_TOKEN: ${{ github.token }}` under the
existing `contents: write`) runs `gh release upload "$TAG" <file> --clobber`, or
warns if the file is absent. A lost record is not lost silently: the check
reports the tag as `no_record`.

### 3. Publication check

`tools/check_registry_receipts.py`, standard library only, with an injectable
HTTP opener for tests.

- Tags and their commits and manifest lists come from the local full clone
  (`git rev-list -n 1`, `git ls-tree`). An empty manifest list is `unobserved`.
- Releases come from the paginated `GET /repos/{repo}/releases`; the asset from
  its API URL with `Accept: application/octet-stream`, and the token added with
  `add_unredirected_header` so it never reaches the storage redirect target. A
  wrong uploader or an unknown record schema is `record_mismatch`. The only
  non-red verdicts are `reported`, `acknowledged` and `pending`. Only a completely read listing can establish absence.
- Verdicts and exit codes as in R8-R12; exit 2 outranks exit 1. All verdicts
  are still printed. A name starting with a digit that is not `X.Y.Z` is
  `unrecognised_tag` unless acknowledged or its leading `X.Y.Z` prefix is
  numerically lower than the floor (`1.0.0-rc1` is skipped, `1.117.5-hotfix` and
  a name without such a prefix are not).
- `.github/release/registry-ack.json`:
  `{"floor": "1.117.5", "acknowledged": [{"tag", "sha", "reason", "approved_by"}]}`,
  changed only by reviewed PR. Unknown keys, wrong types or duplicate tags make
  it `unobserved`. The implementer adds no acknowledgement entry.
- `.github/workflows/agent-registry-publication.yml`: cron `23 */6 * * *` and
  `workflow_dispatch`, job guarded by `github.ref == 'refs/heads/main'`,
  `contents: read`, full clone with `persist-credentials: false`, Telegram
  notification on `failure() || cancelled()` using the existing secrets.

### 4. Runbook

`docs/runbooks/agent-registry-publication.md` (R14), linked from "Paths this
gate does not cover" in `agent-yaml-binding-repin.md`. Resolving a red tag: the
owner verifies or performs publication and any per-agent promotion under the
existing authority, then records an ack entry naming what was checked and which
agents were deliberately left behind. Rollback today is
`mctl_rollback_agent`, which returns only to the `from_version` of the latest
promotion and fails when there is none.

### What slice 1 does not detect

- Whether any version is active: a wrong or stale resolve, a later manual promotion or rollback, or a registry that accepted the POSTs and resolves something else.
- Whether a pre-existing row matches the source (it is only flagged).
- The image: digest, source revision, what CWFTs or workers declare, what a DevLoop ran.
- An image deployed with no `X.Y.Z` git tag in this repository, a new tag numbered at or below the floor (for example on an older line), or a deleted tag.
- A forged record: anyone or any workflow with `contents: write` can upload the asset. This is a detector, not a security boundary.
- The check not running (schedule disabled or delayed). Detection latency is up to about six hours, and nothing blocks the mctl-gitops deploy.
- Hand publication, even correct, stays red until acknowledged, because the publisher cannot read it.

## Alternatives

- Read-back with the publisher token: impossible (POST-only).
- Treating a GitHub Release as evidence: the 1.117.5 incident has one.
- Inferring publication from release-please run history: a held release is cut by a later push, so run head and tag commit need not match, and step outputs are not queryable.
- Treating 409 or a missing record as a release failure: breaks the green release path for older tags and idempotent retry.
- Hotfix workflow first: needs approval and read prerequisites that do not exist.
- Lifting the HOLD, or auto-publishing from mctl-gitops: changes HOLD semantics or adds a second writer.

## Platform impact

- No migration, credential, Vault role, environment or mctl-api change. One new GitHub write: the release job uploads a release asset with its own token.
- The new schedule and workflow edit are active as soon as they merge to `main`. Nothing in the image or registry changes and no deploy follows: 1.118.0 stays held, and these proposals authorize neither lifting the hold nor a backport, image rollout, publication or promotion. No worker/agent-image version skew arises because no runtime code changes.
- If the held 1.118.0 release PR (#1003, merge commit `a0c68b7`) is later cut at that commit, its tool predates the record: the release stays green and the check reports `no_record` until the owner acknowledges it. This is intended.
- If immutable releases are enabled later, uploads fail and tags turn red (fail closed); the design must then be revisited.
- Rollback: revert the PR. Uploaded assets are inert.

## Incident matrix

| Incident | Coverage |
|---|---|
| mctl-telegram#1476 (research proposal reached the implementer; `no_commits`, later `refused-scope`) | Refusal chain not covered by this gate; pre-approval implementability is #997 and refusal typing is #1135. #1151 and #1153 do not cover it. The #1150 issue reports resumes on investigator 1.117.0 returning `proposal-terminal` (not found in the saved #1476 comments): T13 covers the missing publication record behind it; the stale resolve and the resume result are not covered (S2). |
| mctl-telegram#1446 (queued before its dependency merged; `refused-blocked`) | Dependency gate not covered; #1151. Same stale-investigator note and coverage as #1476. |
| mctl-telegram#1572 (partial work recorded complete, issue closed) | not covered by this gate; #1153 |
| mctl-telegram#1584 (amendments accepted by comment; HOLD as text) | not covered by this gate; not covered by #1151 (a merge hold is not a start gate) or #1153; no owning issue identified for text holds or amendment acceptance |

## Follow-up slices (not approved by this proposal)

Each needs its own proposal. The constraints are review results that those
proposals must satisfy.

**S0 prerequisites** (humans and other repositories).
mctl-api: a separate read-only principal for `GET .../versions` and `GET .../resolve`, passing both the gate and the handler admin checks, with its own Vault path; the publisher stays POST-only. Optional: server-side expected-current on promotion, and a publish-only principal. mctl-gitops: Vault roles bound to `job_workflow_ref` at `refs/heads/main`. GitHub: environments with required reviewers and deployment branches limited to `main`. A recorded live 200 from both GETs precedes any merged code that reads.

**S2 read-based verification** (mctl-agents; needs S0 read principal; carries A2 comparison, A4 pins, resolve and DevLoop image, A5 stale resolve).
Compare the stored row on 409 (define the digest-less release row versus a hotfix row with digest). Verify intended against resolved for the agents a run promoted, without reading gitops; test the all-GET-403 outcome as unobserved. Update the `_Registry` fake in `test_promotion_requires_binding.py` to serve reads. Separate scheduled drift check against gitops **declared** state: exact files and keys per agent (including v1alpha2 profile references), CWFT versus worker disagreement as its own verdict, agent scope, resolve 404, a reviewed pin file with schema and reasons reflecting current intentional lags; not a gate on a hotfix run. A read-only execution check comparing recorded `version`/`image_ref` of a run started after promotion; no such run is unobserved.

**S3 hotfix workflow** (mctl-agents; needs S0 and S2; carries A2 digest, A3, A4 dry run, single agent, unapproved promotion, partial failure, HOLD).
All jobs run tooling from `main`; the tag is data read by verified SHA; manifests are extracted for the binding gate, and `--agent` must define whether the unconditional issue-investigator resolver check still runs. Refuse empty or wildcard agent lists. No promote-capable credential before a reviewed environment, and the job refuses if reviewers cannot be verified; the publisher token can promote, so publish needs the same approval unless a publish-only principal exists. A separate read credential for plan and checks. Digest observed through the GHCR token exchange with index-first `Accept` types, and the image revision label must equal the SHA. HOLD: source containment, not a version comparison (`>= manifest` would refuse the legitimate 1.117.1 and says nothing about content), reusing `check_hold.evaluate`, mandatory for the new modes and re-evaluated after approval. `expected_current` is a best-effort precheck until server CAS exists; define the 404 first-promotion sentinel apart from 403/5xx; `reason` carries approver or `unknown`. An explicit rollback mode that handles digest-less rows, changed manifests (re-pin first) and no prior release. Failure semantics of publish-then-promote stated; concurrency only on write jobs, never across an approval wait; if the refresh step moves, update the HOLD and wiring tests (`test_release_hold.py`, `test_promotion_requires_binding.py`, `test_check_binding_hash.py`), job outputs and notifications for failure and cancellation. `id-token` per job only.

**S4 optional** (mctl-gitops): refuse or warn on an mctl-agents bump with no publication record; read-only v1alpha2 binding reporting.

## Open owner decisions

| Decision | Current default |
|---|---|
| Floor tag of the check | `1.117.5`; older tags are not evaluated |
| Cadence of the check and repeat alerts until acknowledged | every 6 hours |
| Who may approve an acknowledgement entry | ordinary reviewed PR (CODEOWNERS; that file calls itself temporary, so once it is removed no owner review is enforced on an entry that turns a red tag green) |
| HOLD rule for hotfix publication (containment, or a reviewed per-SHA allow record) | no new publication path exists; nothing changes |
| Read access shape (S0) | separate read-only principal |
| Whether publish needs approval, or a publish-only principal (S3) | both publish and promote need approval |
| Promotion reviewers and self-review prevention (one release owner may deadlock it) | undecided; S3 blocked on it |
| Which agents are expected to track the deployed tag, and initial pins (S2) | undecided; no drift check yet |

## Unverified

Live registry rows, resolve values, registry id 927 and "binding gate revision
13" (the shadow binding fixture on gitops `main` also reads 13, marked not
promotable). Vault roles and policies. GitHub environment, schedule and
asset-uploader behaviour (platform knowledge, not exercised). Deployed mctl-api
version. GHCR authentication. No tests were run for this amendment.
