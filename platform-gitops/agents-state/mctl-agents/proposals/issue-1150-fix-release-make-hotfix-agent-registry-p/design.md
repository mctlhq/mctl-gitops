# Design: issue-1150-fix-release-make-hotfix-agent-registry-p

## Current state

Three things are deployed separately and can drift apart:

1. **The deployed image.** mctl-gitops `release-deploy.yaml` bumps `agent_image` in
   every `argo-workflows/cluster-templates/cwft-mctl-agents-*.yaml`. The three worker
   `values.yaml` files are moved by reviewed two-commit PRs (prepull, then
   tag+digest), and `release-gates.yaml` group `mctl-agents-workers` refuses
   automated bumps.
2. **The published registry version.** This is an immutable row created by
   `POST /api/v1/agents/{agent}/versions`.
3. **The active binding (v1 release).** This is set by
   `POST /api/v1/agents/{agent}/releases` and read by
   `GET /api/v1/agents/{agent}/resolve`.

How the pieces fit in this repo:

- `orchestrator/temporal/activities/registry.py::resolve_agent_release` resolves the
  v1 release and builds `image_ref` with `_image_ref`. It prefers
  `repo@image_digest` and falls back to `repo:version`.
  `orchestrator/temporal/workflows/dev_loop.py` passes that ref as
  `agent_image` for the investigator (around line 3884), the implementer (around 4496)
  and in-loop shepherd ticks (around 5318). Since A4 (`registry-required` patch), an
  unresolvable investigator or implementer fails the run instead of using the CWFT
  default. **So the registry pin always overrides the CWFT default.** That is
  why a healthy 1.117.5 rollout still ran the 1.117.0 investigator.
- `.github/workflows/release-please.yml` is the only writer. The `binding-gate`
  job runs `tools/check_agent_bindings.py` at the pending release commit. The
  `release-please` job reads `.github/release/hold.json` through
  `.github/release/check_hold.py` and feeds `skip-github-release`. Every step after
  it is gated on `steps.release.outputs.release_created == 'true'`. "Refresh agent
  registry" exchanges a GitHub OIDC token at Vault role `mctl-agents-release` (bound
  to this repo and this workflow file), reads the publisher token from
  `secret/data/platform/mctl-api/registry-publisher`, masks it, and runs
  `tools/publish_agent_release.py "$TAG"`.
- `tools/publish_agent_release.py` already does most of what a hotfix needs:
  - It reads manifests and prompt sources from the tag's tree (`_read_at_tag`, `_tree_paths`).
  - It computes a length-prefixed `prompt_hash`.
  - It takes repeatable `--agent` and `--dry-run` arguments.
  - It gates each agent's promotion on `check_binding_hash.evaluate_promotion`
    before any write, isolates agents from each other, and reports to
    `$GITHUB_STEP_SUMMARY`.

  Its gaps:
  - It always publishes **and** promotes in one call. There is no publish-only or
    promote-only mode.
  - It sends **no `image_digest`**. The comment says the image does not exist yet
    on the release path.
  - It treats a publish **409 as success without comparing** the existing row,
    so a row published from a different SHA or prompt would pass silently.
  - It **never reads back** `/resolve` after promotion, so a promotion that did not
    take effect is reported as green.
  - It has no expected-current (compare-and-set) check and does not record the
    prior version for rollback.
  - `ENVIRONMENT` is a hard-coded `production`.
- `docs/runbooks/agent-yaml-binding-repin.md` "Paths this gate does not cover"
  already lists a manual `release-deploy.yaml` dispatch and manual
  `mctl_publish_agent_version`/`mctl_promote_agent` as uncovered paths. No runbook
  covers a hotfix.
- Tests: `tests/test_publish_agent_release.py` (prompt hash, globs),
  `tests/test_promotion_requires_binding.py` (gate, dry run, mixed release),
  `tests/test_release_hold.py` (hold semantics; asserts every shipping step in
  `release-please.yml` is gated on `release_created`).

**Why the hotfix tag skipped the registry:** 1.117.5 was cut by hand while the
HOLD was on. Because `skip-github-release` was true, release-please created no
release, so `release_created` was never true for it. The image was built and
deployed through mctl-gitops directly. Nothing else in the system calls
`publish_agent_release.py`, and nothing compares the deployed tag with
`/resolve`.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker/values.yaml`:
  `image.tag: "1.117.5"`, `image.digest: sha256:0b06db65...049e`, `strategy.type: Recreate`.
  The header says the tag is bumped by hand, in reviewed PRs.
- `$MCTL_GITOPS_ROOT/services/admins/mctl-agents-worker-exec/values.yaml` and
  `.../mctl-agents-worker-implement/values.yaml`: `image.tag: "1.117.5"`.
- `$MCTL_GITOPS_ROOT/argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml`:
  default `agent_image: ghcr.io/mctlhq/mctl-agents:1.117.5`.
- `$MCTL_GITOPS_ROOT/release-gates.yaml`: group `mctl-agents-workers`, `min_tag: "1.117.0"`.
  It refuses automated bumps.
- `$MCTL_GITOPS_ROOT/release-bindings.yaml`: `ghcr.io/mctlhq/mctl-agents` may only be
  released from `mctlhq/mctl-agents`.
- `$MCTL_GITOPS_ROOT/agent-platform/releases/shadow/`: this is the binding catalog
  `evaluate_promotion` reads.
- Repo `.github/release/hold.json`: `hold: true` (DevLoop M1 / #993 blockers).
  `.release-please-manifest.json`: `1.118.0`.
- `mctl_resolve_agent(issue-investigator, production)` and
  `mctl_resolve_agent(implementer, production)` were refused ("outside the investigate
  scope of this agent run"). `mctl_list_agent_versions(issue-investigator)` was
  refused too. **The registry state was not observed in this run.** The 1.117.5
  resolve comes from the issue text only.

## Proposed solution

The proposal reuses `tools/publish_agent_release.py` as the single registry writer.
It adds a scoped dispatch workflow around it and a read-only drift check.

### 1. Split and harden `tools/publish_agent_release.py`

- `--mode {all,publish,promote}`. `all` is the default and keeps release-please's
  current behaviour. `publish` never calls `/releases`. `promote` never calls
  `/versions` POST. Instead it GETs `/versions` and requires a row equal to the
  intended provenance.
- `--environment {production}` replaces the constant. Only `production` is accepted
  for now; other values exit 2.
- `--expected-sha SHA`: refuse (exit 2, no writes) if `git rev-list -n 1 <tag>` differs.
- `--image-digest sha256:...`: included in the publish payload. A new helper
  `observe_image_digest(tag)` reads the manifest digest of
  `ghcr.io/mctlhq/mctl-agents:<tag>` through the OCI distribution API (`HEAD
  /v2/mctlhq/mctl-agents/manifests/<tag>`, `Docker-Content-Digest`), with a
  `GITHUB_TOKEN` that has `packages: read`. If the two differ, or the read fails,
  the agent is refused. On the release-please path the image does not exist yet,
  so `--image-digest` is omitted there and behaviour is unchanged.
- **409 verification:** on 409, GET `/api/v1/agents/{agent}/versions` and find the
  row for the version. The 409 counts as a no-op only if `git_sha`, `prompt_hash`,
  `image_repository` and `image_digest` all match (an absent digest matches only
  when none was intended). Otherwise the outcome is FAILED with a
  `provenance_mismatch` detail that names the field. The secret-free values are
  printed.
- `--expect-current agent=version` (repeatable, required in `promote` mode on the
  hotfix workflow): before promoting, GET `/resolve`. If the active version differs
  from the expected one, refuse (`current_moved`). The observed prior version goes
  into the outcome, the summary and a `rollback` line
  (`mctl_rollback_agent` / re-promote `<prior>`).
- **Read-back after promotion:** a new function `verify_resolve(agent, version, digest)`
  GETs `/resolve` and `/versions`, then rebuilds the ref with the same
  `_image_ref` logic. To avoid importing Temporal into a tool, the pure function is
  extracted to `orchestrator/registry_ref.py` and imported by both
  `activities/registry.py` and the tool. The outcome is PROMOTED only when the
  resolve returns the version and the ref names the published digest (or
  `repo:version` when no digest was published). Otherwise it is FAILED
  (`resolve_mismatch`).
- **HOLD guard** (`--hold-file`, `--manifest-version`): the tool gets a function
  `hold_blocks(version, hold_ok, manifest_version)`. When the hold is on, any
  version `>= manifest_version` is refused, so the held 1.118.0 cannot be
  promoted through the hotfix door. The workflow fetches both files from `main`
  through the API (the same pattern the hold step uses) and passes them in. A read
  failure counts as a hold.
- **Secret hygiene:** `_request` already keeps the token in a header only. Error
  bodies are passed through a `_redact()` that drops anything matching the token
  value and `Bearer \S+` before truncation to 300 chars. A test asserts that the
  token never appears in stdout, stderr or the summary.
- **Audit:** the summary table gains `actor` (`GITHUB_ACTOR`), `run` (URL), `sha`,
  `digest`, `prior` columns.

### 2. New workflow `.github/workflows/agent-registry-hotfix.yml` (`workflow_dispatch` only)

Inputs:
- `tag` (required)
- `expected_sha` (required, 40 hex)
- `agents` (required, comma-separated, validated against the tag's manifests; `all`
  and empty are rejected)
- `environment` (choice: `production`)
- `mode` (choice: `dry-run`, `publish`, `promote`; default `dry-run`)
- `expected_image_digest` (required for `publish`/`promote`)
- `expected_current` (required for `promote`: `agent=version,...`)
- `confirm_agents` (must equal `agents` for `promote`; a typo guard)

Jobs:
- `plan` (always runs, no secrets beyond `github.token` read scopes): checks out the
  tag with `fetch-depth: 0` and `persist-credentials: false`, runs
  `check_agent_bindings.py` limited to the named agents (new `--agent` flag), and
  runs `publish_agent_release.py --dry-run` with all checks (SHA, digest, hold,
  current). It writes the plan to the summary. This job does not access Vault.
- `publish` (`needs: plan`, `if: mode != 'dry-run'`, `environment: agent-registry-publish`):
  OIDC → Vault role `mctl-agents-registry-hotfix` → publisher token, masked, then
  `--mode publish`.
- `promote` (`needs: publish`, `if: mode == 'promote'`,
  `environment: agent-registry-promote` with required reviewers): this is the owner
  approval gate. It fetches the credential only after approval and runs
  `--mode promote --expect-current ...`, which includes the read-back.
- `concurrency: agent-registry-<environment>`, `cancel-in-progress: false`, so this
  workflow and the release-please refresh never interleave. release-please.yml joins
  the same concurrency group for the refresh step by moving it into its own job with
  that group.
- Permissions: `contents: read`, `id-token: write`, `packages: read`. No write
  scopes on GitHub. No tags are created, and the hold file is never touched.
- A Telegram notification on failure reuses the existing notify pattern.

Promotion therefore requires three things together: a matching gitops binding
(existing gate), approval of the protected environment (owner), and an
expected-current CAS. Publishing alone never changes what DevLoop runs.

### 3. Drift check `tools/check_registry_drift.py` (read-only)

For each agent manifest at the given ref, it reports:
- deployed: the CWFT `agent_image` and worker `image.tag`/`image.digest`, read from
  mctl-gitops `main` through the contents API, reusing `check_binding_hash._fetch`
  retries;
- published: whether a row exists for the deployed tag;
- active: `/resolve`;
- pin: an entry in `.github/release/agent-pins.json` (`{"pins": {"agent":
  {"version": "x", "reason": "..."}}}`, changed only by a reviewed PR).

Verdicts:
- `ok`: active equals the deployed tag, or equals the pin exactly.
- `drift`: exit 1.
- `unobservable`: exit 2, never ok.

v1alpha2 bindings are reported read-only when readable. The check runs as a
final job of the hotfix workflow, after the "Refresh agent registry" step in
release-please, and as a manual step on the release checklist. It is how
"verify effective resolve separately from CWFT readiness" is enforced. Checking
that a **new DevLoop actually ran the new image** stays a runbook step: read
`mctl_list_agent_executions` for the next run and compare `agent_version` and the
image. Automating it would need a run to exist.

### 4. Docs

- A new `docs/runbooks/agent-registry-hotfix.md`. It covers the source-pinned path
  (tag → SHA → image digest → manifest → prompt hash), authority (who dispatches,
  who approves, which Vault role, which token), failure modes (409 mismatch, digest
  mismatch, current moved, resolve mismatch, partial failure, HOLD refusal), and
  rollback.
- A release checklist with three explicit columns: deployed image, published
  version, active binding.
- `agent-yaml-binding-repin.md` "Paths this gate does not cover" is updated to point
  at the new workflow.

## Alternatives

- **Trigger publication automatically from mctl-gitops when the worker tag
  changes.** This was rejected. It moves registry authority into a second repo,
  creates a second writer, and would silently promote every agent. The issue
  explicitly forbids both.
- **Let operators keep using `mctl_publish_agent_version` / `mctl_promote_agent`
  by hand, plus a runbook.** This was rejected. It is the path that failed: no
  provenance recomputation (the prompt hash was copied by hand historically), no
  binding gate, no read-back, and no structural check that it happened.
- **Lift the HOLD temporarily and cut the hotfix through release-please.** This was
  rejected. release-please would cut from `main` (1.118.0, the held content), not
  from the hotfix branch, and it publishes and promotes all agents. It also
  changes HOLD semantics.
- **Publish and promote in one dispatch without environment approval.** This was
  rejected. It fails "no bypass of owner approval". Publishing is harmless, but
  promotion changes production behaviour.

## Platform impact

- **Migrations:** none in this repo's data. External prerequisites:
  - a Vault JWT role `mctl-agents-registry-hotfix` (read only the publisher path;
    bound to repo, workflow file and environment claim);
  - two GitHub Environments with reviewers;
  - possibly the publisher principal in mctl-api getting `GET /resolve` and
    `GET /versions` (see open questions).
- **Backward compatibility:** `publish_agent_release.py <tag>` with no new flags
  keeps today's release-please behaviour, plus the 409 verification and the resolve
  read-back. Both can newly fail a release. That is intended: no false green. A
  historical row published with no digest still verifies when no digest is
  intended. `_image_ref` is moved, not changed, so recorded Temporal histories are
  unaffected (pure helper, not workflow code).
- **Risks and mitigations:**
  - Read-back denied by publisher scope → the release-please step turns red. Mitigation:
    ship the read-back behind detection of a 403 as `unobservable` (exit 2) with a
    clear message, and land the mctl-api scope change first.
  - A GHCR digest read needs `packages: read`. A private package read failure refuses
    publication (fail closed).
  - The concurrency group delays a release refresh while a hotfix is pending
    approval. This is acceptable and visible.
  - Operator error in `expected_current` → refusal, no write.
- **Resources:** negligible (GitHub-hosted runners, a few HTTP calls per agent).
