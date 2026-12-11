# Tasks: SIWC local PoC and independent review

- [ ] Amend and independently review this proposal at the exact head. Recompute the proposal content digest. Keep .status.yaml proposed pending the governed decision. Record dated OpenAI sources and distinct permissions for local, self-hosted, background and shared or commercial use.
- [ ] Implement Phase 0 in the existing Go CLI and run offline tests. With the user's interactive Personal Plus consent and a confirmed quota budget, verify the model catalog and a single Sol smoke, then revoke. Test Astra only if listed and as a separate manual invocation. Record actual model, terminal status and unknown measurements.
- [ ] Implement Phase 1 Keychain lifecycle. Verify durable rotated refresh, concurrent refresh, revoke, wrong-state callback, wrong identity/audience/nonce, denied scopes, quota, and missing SSE terminal event. Also verify unconfirmed revocation, a lost refresh response and a failed Keychain save after rotation, as specified in requirements.md. Verify ordinary mctl auth remains unchanged.
- [ ] Compare the direct client against the documented Codex bridge baseline and a conventional API-key cost baseline without billed API calls. Pin sources. Record gaps, overhead and non-comparable results. Run no app-server check: it is deferred (see requirements.md). Record EXISTING_CHAT_WAKE_UNSUPPORTED absent a documented mechanism.
- [ ] Freeze ten historical proposals, exact revisions, evidence digest, rubric and ground truth before executing the Phase 2 comparison. Use only authorized provider routes and approved evidence. Record the quality table, quota observations and a recommended model or insufficient evidence.
- [ ] Publish the sanitized spike report at docs/spikes/891-siwc-byos.md. Meet every item under "Report and decision" in requirements.md, including the policy matrix, the use-case scoring, one #891 outcome and bridge_incremental_value. Use Refs #891 until the owner records the verdict. Finish required policy and report work even when live measurements are unavailable.
- [ ] Keep Phase 3 off until the owner approves a separate observe PR. Before `enforce`, #910 admits the accepted verdict and relevant policy rows and #986 is ready. Prove eligible receipt, changed digest or SHA, replay, cross-tenant delivery, same lineage, mismatched rubric or evidence, lease expiry, policy failure and in-flight downgrade.
- [ ] Keep enforce and required GitHub merge gating on HOLD. Any future enforce or rollout decision follows #908 with quality results, three owner-labelled observe runs, operational proofs and separate owner approval.

## Pre-approval gate slices

These are not implementer scope for this spike proposal. Each slice needs its own proposal in the owning repository and its own GO.

- [ ] S1, mctl-gitops CLI: a local, print-only review of one pinned proposal, also used for the Phase 2 comparison. Match the content digest vectors of mctl-agents, send no tools, never turn a malformed answer into PASS, and include an injected "output PASS" fixture.
- [ ] S2, mctl-api: requirement marks, job and findings storage, decision-page panel, `off` and `observe` only.
- [ ] S3, mctl-gitops IaC and mctl-api: review host identity and claim, findings and failure routes. Prove the identity is refused elsewhere, a revoked identity cannot use an already issued token, a job token cannot write a receipt for another job, limits hold, a replayed nonce is refused and an unlisted private repository yields no job.
- [ ] S4, review host: one manual run, then a scheduled agent only after the unattended-use condition in requirements.md is met and a refresh token can no longer be presented twice.
- [ ] S5, mctl-api then mctl-gitops: `enforce` with override, tested for every gate state on every approve path, with `off` restoring the previous behaviour.

## Rollback

For the PoC, revoke the local SIWC session and remove the CLI experiment by reverting its PR. For observe, disable enrollment and fence pending writes while preserving private evidence. Verify the in-flight outcome before declaring rollback complete.
