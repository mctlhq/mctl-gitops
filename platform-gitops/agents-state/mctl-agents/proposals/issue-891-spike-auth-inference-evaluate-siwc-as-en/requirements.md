# Spike #891: Personal ChatGPT plan usage in the mctl CLI

## Scope and decision

GO WITH AMENDMENTS authorizes local OAuth smoke and credential lifecycle development. The initial runtime is the existing Go CLI on a user-controlled Mac, with Personal Plus and direct Responses without tools. Business and the running Codex on Mac mini are outside the experiment. This replaces the earlier isolated Go module and Codex-first experiment. The proposal's workflow status stays proposed until the existing digest-bound owner decision is recorded.

Separate decisions govern release of real historical evidence, DevLoop observe, automated enforce and any required GitHub merge gate. OpenAI's local OSS authorization must apply to the actual deployment. A user connects their own ChatGPT plan and runs their own MCTL jobs. OpenAI credentials stay on the local host. Shared hosting, commercial service and multi-user dispatch need a separate policy decision. No credential sharing, account pooling, general-purpose proxy or paid fallback.

## Acceptance

- Phase 0 uses dynamic client registration, verified ID token, issued client ID, stable host ID, loopback PKCE S256, state and nonce. Request all six documented scopes including offline_access. Run at most one synthetic inference per manual invocation, then revoke the in-memory session.
- Phase 1 adds a dedicated macOS Keychain session, status, discovery, serialized refresh, revocation and fresh negative tests. Existing MCTL login and Codex credentials remain separate. All automated tests use fake credentials.
- Phase 2 uses ten pinned historical proposals with adjudicated findings, identical approved inputs and separate hidden labels. Record discovered and missed P0/P1, false positives, latency, tokens and observed quota for Sol, Astra, Claude and Antigravity. Mark blocked models, incomplete results and unavailable measurements explicitly.
- Phase 3 starts off and requires separate approval for observe. Use a manually invoked local pull with one job per invocation, one concurrent job, three jobs per day, a 300-second deadline, zero quota retries and no fallback. Quota exhaustion is UNOBSERVABLE.
- Phase 4 is HOLD. An optional future enforce stage must satisfy #908 and receive separate approval. Required GitHub merge gating stays on HOLD.

Report and decision
- WHEN the spike completes THE SYSTEM SHALL provide `docs/spikes/891-siwc-byos.md` with a current-state map of `cli/mctl` auth, config and credential ownership; the end-user journey from `mctl auth login` to the first SIWC-backed inference; the policy matrix; the measurements table; and a `## Decision` section with exactly one token from the Outcomes list.
- WHEN the policy matrix is written THE SYSTEM SHALL give each of the 10 deployment shapes in the issue exactly one of `ALLOWED`, `NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`, with a source URL, the date it was read and the architectural consequence.
- IF a policy rule cannot be found in a current OpenAI source THEN THE SYSTEM SHALL classify the shape conservatively (`NOT_ALLOWED` or `NEEDS_OPENAI_HOSTED/COMMERCIAL_ACCESS`), mark the evidence as `UNSOURCED`, and never as `ALLOWED`.
- WHEN a measurement was not taken THE SYSTEM SHALL record it as `UNMEASURED`, never as zero or absent.
- WHEN a result was observed only on the owner account THE SYSTEM SHALL label it `owner-dogfood-only` and keep it apart from the behaviours proven generically by the fake fixture.
- WHEN the report compares the integration options THE SYSTEM SHALL score the 7 use cases in the issue on user experience, MCTL identity, inference identity, credential owner, runtime owner, quota owner, policy fit, operational burden and failure UX.
- IF neither the direct-CLI path nor the CLI-plus-Codex path demonstrates a concrete need for a long-lived local process THEN THE SYSTEM SHALL record `NO_ADAPTER_NEEDED_FOR_SIWC` and shall not exercise the #746 thin adapter.
