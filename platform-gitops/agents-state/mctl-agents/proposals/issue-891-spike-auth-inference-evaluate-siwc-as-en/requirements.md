# Spike #891: Personal ChatGPT plan usage in the mctl CLI

## Scope and decision

The reviewed direction is GO WITH AMENDMENTS, scoped to local OAuth smoke and credential lifecycle development. Merging this text grants no execution authority: only the digest-bound owner decision does. The initial runtime is the existing Go CLI on a user-controlled Mac, with Personal Plus and direct Responses without tools. Business and the running Codex on Mac mini are outside the experiment. This replaces the earlier isolated Go module and Codex-first experiment. The proposal's workflow status stays proposed until the existing digest-bound owner decision is recorded.

Separate decisions govern release of real historical evidence, DevLoop observe, automated enforce and any required GitHub merge gate. OpenAI's local OSS authorization must apply to the actual deployment. A user connects their own ChatGPT plan and runs their own MCTL jobs. OpenAI credentials stay on the local host. Shared hosting, commercial service and multi-user dispatch need a separate policy decision. No credential sharing, account pooling, general-purpose proxy or paid fallback.

## Outcomes list

The spike ends with exactly one of: `ADOPT_SIWC_MCTL_CLI`, `ADOPT_SIWC_CLI_PLUS_CODEX`, `ADOPT_SIWC_CLI_PLUS_THIN_ADAPTER`, `DEFER_COMMERCIAL_HOSTED_ACCESS`, `REJECT_SIWC_FOR_MCTL`.

## Owner decision, 2026-12-06: independent review before DevLoop approval

This records the target behaviour. It authorizes no server change, identity, flag, deployment or live job. Each of those needs its own proposal in the owning repository and its own approval.

- A pull worker on a dedicated user-controlled Mac reviews a proposal automatically before the human MFA decision. The SIWC credential stays on that host and the model gets no tools.
- Without a PASS for the current content digest, approve is blocked. The owner may override with a written reason, which is audited. Reject is never blocked, and reviewer unavailability never hard-stops work.
- Review is required for a proposal that matches a server-side allowlist or carries a marking label (either one is enough). Proposal text, PR text and model output are never inputs to that decision.
- The allowlist is also the data-sharing boundary: issue text from a private repository goes to the provider only when that repository is listed explicitly. A label on a private repository that is not listed still requires review, but nothing is sent to the provider: the gate is `unobservable` and only an override approves.
- A PASS covers the proposal content digest and the issue text that was reviewed. A later issue edit makes it `stale`.

Automatic invocation requires a dated OpenAI source or written answer that permits unattended use of this authorization. Without it the review stays manually invoked.

## Acceptance

- Phase 0 uses dynamic client registration, verified ID token, issued client ID, stable host ID, loopback PKCE S256, state and nonce. Request all six documented scopes: `openid`, `profile`, `email`, `offline_access`, `resource.invoke`, `chatgpt.tokens.use.direct`. Run at most one synthetic inference per manual invocation, then revoke the in-memory session.
- No SIWC operation prints a token, passes it in argv, writes it to a CI artifact, or sends it to mctl-api, Vault, GitOps or GitHub Actions.
- No code path is keyed on admin or owner identity. A test proves the flow completes for a non-admin MCTL user with no groups.
- Phase 1 adds a dedicated macOS Keychain session, status, discovery, serialized refresh, revocation and fresh negative tests. Existing MCTL login and Codex credentials remain separate. All automated tests use fake credentials.
- Phase 2 uses ten pinned historical proposals with adjudicated findings, identical approved inputs and separate hidden labels. Record discovered and missed P0/P1, false positives, latency, tokens and observed quota for Sol, Astra, Claude and Antigravity. Mark blocked models, incomplete results and unavailable measurements explicitly.
- Phase 3 starts off and requires separate approval for observe. Use a manually invoked local pull with one job per invocation, one concurrent job, three jobs per day, a 300-second deadline, zero quota retries and no fallback. Quota exhaustion is UNOBSERVABLE.
- Phase 4 activation is HOLD. Switching the pre-approval gate to enforce must satisfy #908, include the Phase 2 results, at least three owner-labelled observe reviews and zero false PASS results on mutation fixtures, and receive separate approval. Required GitHub merge gating stays on HOLD; the pre-approval gate is not a GitHub merge gate.

## Report and decision

The deployment shapes and use cases referred to below are the ones listed in mctlhq/mctl-agents#891.

- WHEN the spike completes THE SYSTEM SHALL report `bridge_incremental_value: YES | NO | UNPROVEN` separately from the outcome token, with evidence.
- WHEN the spike completes THE SYSTEM SHALL provide `docs/spikes/891-siwc-byos.md` with a current-state map of `cli/mctl` auth, config and credential ownership; the end-user journey from `mctl auth login` to the first SIWC-backed inference; the policy matrix; the measurements table; and a `## Decision` section with exactly one token from the Outcomes list.
- WHEN the policy matrix is written THE SYSTEM SHALL give each of the 10 deployment shapes in the issue exactly one of `ALLOWED`, `NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`, with a source URL, the date it was read and the architectural consequence.
- IF a policy rule cannot be found in a current OpenAI source THEN THE SYSTEM SHALL classify the shape conservatively (`NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`), mark the evidence as `UNSOURCED`, and never as `ALLOWED`.
- WHEN a measurement was not taken THE SYSTEM SHALL record it as `UNMEASURED`, never as zero or absent.
- WHEN a result was observed only on the owner account THE SYSTEM SHALL label it `owner-dogfood-only` and keep it apart from the behaviours proven generically by the fake fixture.
- WHEN the report compares the integration options THE SYSTEM SHALL score the 7 use cases in the issue on user experience, MCTL identity, inference identity, credential owner, runtime owner, quota owner, policy fit, operational burden and failure UX.
- IF neither the direct-CLI path nor the CLI-plus-Codex path demonstrates a concrete need for a long-lived local process THEN THE SYSTEM SHALL record `NO_ADAPTER_NEEDED_FOR_SIWC` and shall not exercise the #746 thin adapter.
