# Tasks: issue-1150-fix-release-make-hotfix-agent-registry-p

- [ ] 1. Extract `_image_ref` from `orchestrator/temporal/activities/registry.py` into `orchestrator/registry_ref.py`. Re-import it in the activity under the same name. — DoD: `tests/test_workflow_replay.py` and the existing registry tests pass unchanged, and the activity signature is unchanged.
- [ ] 2. Add `--mode {all,publish,promote}`, `--environment`, `--expected-sha` and `--image-digest` to `tools/publish_agent_release.py`, and send `image_digest` when it is given. (depends on 1) — DoD: with no new flags the behaviour equals today's. `publish` mode never calls `/releases`. `promote` mode never POSTs `/versions`. A SHA mismatch exits 2 before any request.
- [ ] 3. Add `observe_image_digest(tag)` (OCI `HEAD` manifest, `Docker-Content-Digest`) and refuse the agent when the observed digest differs from `--image-digest` or cannot be read. (depends on 2) — DoD: unit tests with an injected httpx transport cover match, mismatch, 401/404/5xx.
- [ ] 4. On publish 409, GET `/versions` and compare `git_sha`, `prompt_hash`, `image_repository` and `image_digest`. Only a full match is a no-op, otherwise FAILED `provenance_mismatch`. (depends on 2) — DoD: tests for an identical retry, each differing field, and a missing row.
- [ ] 5. Add `--expect-current agent=version` (CAS against `/resolve`, prior version recorded) and `verify_resolve` read-back after promotion using `registry_ref._image_ref`. (depends on 1, 2) — DoD: `current_moved` and `resolve_mismatch` outcomes fail the run. The prior version appears in the summary with a rollback hint. A 403 on a read is `unobservable`, never success.
- [ ] 6. Add the HOLD guard `hold_blocks()` with the `--hold-file` and `--manifest-version` inputs. A read failure counts as a hold. — DoD: while the hold is on, a version >= the manifest version is refused. Lower hotfix versions are allowed. The tool never writes the hold file.
- [ ] 7. Add `_redact()` for error bodies, and audit columns (actor, run, sha, digest, prior) in `_report`. — DoD: a test injects a token-echoing error body and asserts the token is absent from stdout, stderr and the summary.
- [ ] 8. Add `--agent` filtering to `tools/check_agent_bindings.py`. — DoD: an existing full-run test is unchanged, and a filtered run checks only the named agents.
- [ ] 9. Add `tools/check_registry_drift.py` and `.github/release/agent-pins.json` (initially `{"pins": {}}`). (depends on 1) — DoD: verdicts are `ok`/`drift`/`unobservable` with exit codes 0/1/2. A pin matches only its exact version. v1alpha2 state is reported read-only when it can be read.
- [ ] 10. Add `.github/workflows/agent-registry-hotfix.yml` with the `plan`, `publish` (env `agent-registry-publish`) and `promote` (env `agent-registry-promote`) jobs, a final drift-check job, a concurrency group `agent-registry-production`, and least-privilege permissions. (depends on 2-9) — DoD: `workflow_dispatch` only. Inputs are validated (no `all`/empty agents, `confirm_agents == agents` for promote). Vault is accessed only in the publish/promote jobs. The token is masked.
- [ ] 11. In `.github/workflows/release-please.yml`, put "Refresh agent registry" in the same concurrency group and run `check_registry_drift.py` for the released tag after it. (depends on 5, 9) — DoD: `tests/test_release_hold.py` still passes. A resolve mismatch fails the job and triggers the existing Telegram notification.
- [ ] 12. Write `docs/runbooks/agent-registry-hotfix.md` (path, authority, failure modes, rollback, release checklist with deployed image / published version / active binding). Update "Paths this gate does not cover" in `docs/runbooks/agent-yaml-binding-repin.md`. — DoD: the runbook explains why 1.117.5 skipped the registry, and states that external prerequisites (Vault role, environments, mctl-api read scope) must exist before first use.
- [ ] 13. Track the external prerequisites as linked issues: the Vault role `mctl-agents-registry-hotfix` in mctl-gitops, the publisher read scope in mctl-api, and the GitHub Environment reviewers. — DoD: issues are filed and referenced from the runbook. None of them is activated by this change.

## Tests

- [ ] T1. Single-agent hotfix: `--agent issue-investigator --mode publish` at a tag publishes only that agent with the digest, and makes no `/releases` call.
- [ ] T2. Single-agent promote with a matching binding, matching row, expected current and successful read-back → PROMOTED. Other agents are untouched.
- [ ] T3. Deliberate older pin: the drift check with a pin `shepherd=1.117.0` passes when resolve is 1.117.0 and fails when resolve is 1.117.5 or 1.116.0.
- [ ] T4. Duplicate/retry: a 409 with an identical row is a no-op success. A 409 with a different `git_sha`, `prompt_hash` or digest is FAILED. A re-run of promote for an already-active version passes the CAS only when `expected_current` names it.
- [ ] T5. Partial failure: with two agents, where one has a digest mismatch, the other is still published and the exit is 1. Promote then processes only agents with a verified row.
- [ ] T6. HOLD: with the hold on and manifest 1.118.0, tag 1.118.0 is refused and tag 1.117.6 is allowed. An unreadable hold file is a hold.
- [ ] T7. Unapproved promotion: a workflow structure test asserts that the `promote` job uses `environment: agent-registry-promote`, that Vault login appears only after that environment is declared, and that no job other than publish/promote references the publisher Vault path. A tool test asserts that a `promote` without `--expect-current` exits 2.
- [ ] T8. SHA pin: a tag moved to a different commit than `--expected-sha` exits 2 with no HTTP calls.
- [ ] T9. Read-back: a resolve returning the old version, or a ref without the digest, is FAILED `resolve_mismatch`. A 403 on resolve is `unobservable`.
- [ ] T10. Secret hygiene: the token is never present in any output stream or the summary.
- [ ] T11. Dry run: every mode under `--dry-run` makes zero write requests (transport records methods) and prints SHA, digest, prompt hash, verdict and current version per agent.
- [ ] T12. Backward compatibility: `publish_agent_release.py <tag>` with no new flags produces the same request sequence as today plus the read-back GETs.

## Rollback

- Code: revert the PR. release-please returns to the current publish-and-promote step, and the new workflow file disappears. No data migration is involved.
- Registry: versions are immutable and stay published, which is harmless. To undo a promotion, use the prior version recorded in the run summary: `mctl_rollback_agent` (it reverts to the audited `from_version`) or a hotfix-workflow `promote` of that exact prior version with `expected_current` set to the bad one. Both go through owner approval.
- If the read-back or drift check produces false failures (for example the publisher lacks read scope), set the check to report-only in a reviewed PR. Do not remove it.
