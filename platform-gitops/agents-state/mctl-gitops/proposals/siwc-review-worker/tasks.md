# Tasks: SIWC review worker

Each slice needs its own owner GO. Tests use fake credentials, a fake Keychain, a fake transport and no live OpenAI, MCTL or GitHub call. Every safety test is shown failing with its defect restored.

## W1: refresh protection and CI (useful alone)

- [ ] Add `refresh_attempted`. Tests: after a lost response, a failed save of the replacement and a crash between save and exchange, the next command makes no token request (save the marker after the exchange); a failed marker save makes no token request (ignore the save error); a transport that asks for a retry gets no second refresh body (leave `GetBody` set).
- [ ] `cli-mctl.yml`: run `go test ./...`; add a macOS job that builds and vets with cgo.
- [ ] Fix the version path in the `Makefile`.

## W2: identity as code, no key yet (after mctl-api slice 2 is released)

- [ ] `review-host.tf` (user only), audience entry, Secret, ConfigMap, Argo manifests, values. `scripts/check-mctl-api-oidc-config.py` passes. The plan contains no delete.
- [ ] Restart mctl-api, then set `PROPOSAL_REVIEW_HOST_REQUIRED=true` and confirm it starts. The key comes in W4 and is not added without that value.

## W3: worker command

- [ ] Exported rebuild and evaluate functions in `internal/review`; typed request errors; `keygen`, `check`, `enable`, `disable`, `status`, `run`; README.
- [ ] Tests, with the defect that must turn each red:
  - No consent, expired, malformed, other version or other account: no claim and no request (treat a read error as consent).
  - `disable` during the model call cancels it and reports `consent_revoked` (check consent only at start).
  - Unusable session: no claim (claim before the session).
  - Changed evidence, wrong digest, a commit not on `main`, unlisted author, empty author list, failed read: no model request (skip the rebuild or the ancestor check; treat empty as any).
  - Exactly one model request without `tools` on success, timeout, quota error and bad output (add a retry or fallback).
  - Each row of the failure table sends its reason code; no failure uploads findings (upload an empty list).
  - Quota exhaustion pauses claims; 400, 401 and 403 halt them.
  - Resend after 503 reuses the same bytes and stops at the deadline, 401 or 409.
  - Oversized results are refused, not truncated.
  - With `MCTL_TOKEN` and a stored `mctl` sign-in present, neither is sent; no secret appears in output or upload, including one echoed by the model.
  - The host rebuild matches the evidence fixtures added in mctl-api slice 1.
  - `keygen` and `check` print no private key or token.

## W4: host, one manual run, then the schedule

- [ ] The owner has approved the mctl-api observe change for the first claim. Owner re-checks the policy basis, confirms the account preconditions and who can edit issues in listed repositories.
- [ ] Create the account, install the binary, run `keygen`; add the public key by pull request (no delete in the plan).
- [ ] `check`: `whoami` is the review host principal and the other read is refused. Then sign in with ChatGPT and run `enable`.
- [ ] Manual end-to-end run: with one queued job for an owner-initiated public proposal, run `review-worker run` once by hand. Confirm the verdict, findings and digest on the decide page, that approve and reject are unchanged, and one claim in the audit log. Record model, latency, usage and usefulness on mctlhq/mctl-agents#891.
- [ ] Load the LaunchAgent and trigger it once: with a second job, no Keychain prompt with another account in front and the screen locked. Then rebuild and repeat `status` through launchd.
- [ ] Confirm another account cannot read the session, key, consent or replace the binary.
- [ ] Merge the alert rules with rule tests (fires with no series, silent while polling and with one job in flight) and the routing. Stop the LaunchAgent and see the alert arrive.
- [ ] Reboot once and confirm the documented behaviour.
- [ ] Record the key expiry date and a renewal reminder before it.

## Rollback

1. `mctl openai review-worker disable` and unload the LaunchAgent.
2. Remove the alert rules.
3. Set `PROPOSAL_REVIEW_MODE=off` if the server side should stop too.
4. To remove the host for good: `mctl auth openai logout`, then the identity steps in design.md "Kill switches", item 4, then delete the key file and the account.
5. Revert the CLI changes if needed, signing out first. Keeping the W1 protection is preferred.

Approve and reject never depend on the worker, so rollback does not affect pending DevLoops.
