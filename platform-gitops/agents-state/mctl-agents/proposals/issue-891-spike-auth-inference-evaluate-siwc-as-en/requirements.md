# Spike #891: Personal ChatGPT plan usage in the mctl CLI

## Scope and decision

The reviewed direction is GO WITH AMENDMENTS, scoped to local OAuth smoke and credential lifecycle development. Merging this text grants no execution authority: only the digest-bound owner decision does. The initial runtime is the existing Go CLI on a user-controlled Mac, with Personal Plus and direct Responses without tools. Business and the running Codex on Mac mini are outside the experiment. This replaces the earlier isolated Go module and Codex-first experiment. The proposal's workflow status stays proposed until the existing digest-bound owner decision is recorded.

Separate decisions govern release of real historical evidence, DevLoop observe, automated enforce and any required GitHub merge gate. OpenAI's local OSS authorization must apply to the actual deployment. A user connects their own ChatGPT plan and runs their own MCTL jobs. OpenAI credentials stay on the local host. Shared hosting, commercial service and multi-user dispatch need a separate policy decision. No credential sharing, account pooling, general-purpose proxy or paid fallback.

## Outcomes list

The spike ends with exactly one of: `ADOPT_SIWC_MCTL_CLI`, `ADOPT_SIWC_CLI_PLUS_CODEX`, `ADOPT_SIWC_CLI_PLUS_THIN_ADAPTER`, `DEFER_COMMERCIAL_HOSTED_ACCESS`, `REJECT_SIWC_FOR_MCTL`.

## Owner decision, 2026-12-07: deferred experiments

These parts of mctlhq/mctl-agents#891 are deferred, not rejected. They have no acceptance test here and are not implementer scope. Running any of them needs an amendment of this proposal, or its own proposal, and a new decision.

| Deferred | Source in the issue |
|---|---|
| Client-side function or custom-tool round trip, including a tool proposal refused by MCTL policy | experiment D.2; 2026-11-19 addendum, item 3 |
| Multi-turn continuation with client-managed history | experiment D.3; addendum, item 3 |
| Codex app-server started by `mctl` with a CLI-owned SIWC grant, including the 2026-11-22 `GO_LOCAL_SIWC_CODEX` research path | experiment E; issue comment of 2026-11-22 |
| Live same-input run of the existing Codex thread (A) against direct Responses (B) | addendum, item 3 |

What this means for the report:

- Tool-call correctness, resume and history behaviour, Codex compatibility, and latency or process overhead against Codex are `UNMEASURED`.
- `ADOPT_SIWC_CLI_PLUS_CODEX` cannot be chosen, because nothing measures it.
- `ADOPT_SIWC_MCTL_CLI` may be chosen only for single-request inference without tools, and the decision section SHALL state that limit.

## Owner decision, 2026-12-08: observe verdicts for the owner

For display only (mode `observe`: the verdict is shown and changes no decision), for the owner's own work:

- #908, #910 and #986 are not preconditions. All of them, with the #908 authorization dependencies, are preconditions again before `enforce`.
- The review host may pull and run jobs unattended after explicit, expiring consent.
- mctl-api seals the receipt itself from the uploaded findings. Public worker receipt ingestion stays off.
- The owner re-checks the OpenAI terms at least every 90 days and when they change, instead of a check before every job.
- Only DevLoops whose start mctl-api itself recorded are reviewed. Intake-poller and mctl-agents CLI starts are not.
- Accepted risk: people with write access to a reviewed repository can change the issue text that is sent. Only repositories where that is the owner and the owner's automations are enrolled.

The contracts are in `agents-state/mctl-api/proposals/siwc-review-observe` and `agents-state/mctl-gitops/proposals/siwc-review-worker`. This decision authorizes no implementation.

## Owner decision, 2026-12-06: independent review before DevLoop approval

This records the target behaviour. It authorizes no server change, identity, flag, deployment or live job. Each of those needs its own proposal in the owning repository and its own approval.

- A pull worker on a dedicated user-controlled Mac reviews a proposal automatically before the human MFA decision. The SIWC credential stays on that host and the model gets no tools.
- Without a PASS for the current content digest, approve is blocked. The owner may override with a written reason, which is audited. Reject is never blocked, and reviewer unavailability never hard-stops work.
- Review is required for a proposal that matches a server-side allowlist or carries a marking label (either one is enough). Proposal text, PR text and model output are never inputs to that decision.
- The allowlist is also the data-sharing boundary: issue text from a private repository goes to the provider only when that repository is listed explicitly. A label on a private repository that is not listed still requires review, but nothing is sent to the provider: the gate is `unobservable` and only an override approves.
- A PASS covers the proposal content digest and the issue text that was reviewed. A later issue edit makes it `stale`.

Automatic invocation requires a dated OpenAI source or written answer that permits unattended use of this authorization. Without it the review stays manually invoked. The source read on 2026-12-07 and its limits are recorded in the policy basis of the two proposals named above.

## Acceptance

- Phase 0 uses dynamic client registration, verified ID token, issued client ID, stable host ID, loopback PKCE S256, state and nonce. Request all six documented scopes: `openid`, `profile`, `email`, `offline_access`, `resource.invoke`, `chatgpt.tokens.use.direct`. Run at most one synthetic inference per manual invocation, then revoke the in-memory session.
- No SIWC operation prints a token, passes it in argv, writes it to a CI artifact, or sends it to mctl-api, Vault, GitOps or GitHub Actions.
- No code path is keyed on admin or owner identity. A test proves the flow completes for a non-admin MCTL user with no groups.
- Phase 1 adds a dedicated macOS Keychain session, status, discovery, serialized refresh, revocation and fresh negative tests. Existing MCTL login and Codex credentials remain separate. All automated tests use fake credentials.
- WHEN `logout` or `smoke` cannot confirm revocation at the provider THE SYSTEM SHALL report it as unconfirmed, tell the user to disconnect the app in ChatGPT settings, and never report a confirmed revocation. `logout` still clears the local tokens.
- WHEN a refresh fails, its response is lost, or the rotated session cannot be saved to Keychain THE SYSTEM SHALL fail the command without retrying, tell the user to sign out and sign in again, and, if it holds a replacement token, try to revoke it and report a failure of that attempt.
- Known gap: after such a failure the old refresh token stays in Keychain, so a later manual command can present it again. Before any unattended invocation THE SYSTEM SHALL record that a refresh was attempted and never present that token twice.
- Phase 2 uses ten pinned historical proposals with adjudicated findings, identical approved inputs and separate hidden labels. Record discovered and missed P0/P1, false positives, latency, tokens and observed quota for Sol, Astra, Claude and Antigravity. Mark blocked models, incomplete results and unavailable measurements explicitly.
- Phase 3 starts off and requires separate approval for observe. One job per invocation, one concurrent job, three jobs per day, a 300-second deadline, zero quota retries and no fallback. Invocations may be scheduled under the 2026-12-08 decision. Quota exhaustion is UNOBSERVABLE.
- Phase 4 activation is HOLD. Switching the pre-approval gate to enforce must satisfy #908, #910 and #986, include the Phase 2 results, at least three owner-labelled observe reviews and zero false PASS results on mutation fixtures, and receive separate approval. Required GitHub merge gating stays on HOLD; the pre-approval gate is not a GitHub merge gate.

## Report and decision

The deployment shapes and use cases referred to below are the ones listed in mctlhq/mctl-agents#891.

- WHEN the spike completes THE SYSTEM SHALL report `bridge_incremental_value: YES | NO | UNPROVEN` separately from the outcome token, with evidence.
- WHEN the spike completes THE SYSTEM SHALL provide `docs/spikes/891-siwc-byos.md` with a current-state map of `cli/mctl` auth, config and credential ownership; the end-user journey from `mctl auth login` to the first SIWC-backed inference; the policy matrix; the measurements table; and a `## Decision` section with exactly one token from the Outcomes list.
- WHEN the policy matrix is written THE SYSTEM SHALL give each of the 10 deployment shapes in the issue exactly one of `ALLOWED`, `NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`, with a source URL, the date it was read and the architectural consequence.
- IF a policy rule cannot be found in a current OpenAI source THEN THE SYSTEM SHALL classify the shape conservatively (`NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`), mark the evidence as `UNSOURCED`, and never as `ALLOWED`.
- WHEN a measurement was not taken THE SYSTEM SHALL record it as `UNMEASURED`, never as zero or absent.
- WHEN a result was observed only on the owner account THE SYSTEM SHALL label it `owner-dogfood-only` and keep it apart from the behaviours proven generically by the fake fixture.
- WHEN the report compares the integration options THE SYSTEM SHALL score the 7 use cases in the issue on user experience, MCTL identity, inference identity, credential owner, runtime owner, quota owner, policy fit, operational burden and failure UX.
- IF neither the direct-CLI path nor the CLI-plus-Codex path demonstrates a concrete need for a long-lived local process THEN THE SYSTEM SHALL record `NO_ADAPTER_NEEDED_FOR_SIWC` and shall not exercise the #746 thin adapter. While the Codex experiment is deferred, that record rests on the direct path only and SHALL say so.
