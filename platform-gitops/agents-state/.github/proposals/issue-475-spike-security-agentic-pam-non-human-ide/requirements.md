# Agentic PAM and Non-Human Identity spike: zero standing privileges for governed agent runs (Teleport vs native MCTL)

## Context

mctlhq/.github#475 is a P1 research-only spike under the security coordination
parent #417. The owner's GO_RESEARCH (2026-12-09) authorizes one investigator
run and a source-pinned proposal. It does not authorize implementation, live
probes, credential or permission changes, procurement, Teleport trial
registration or deployment. The question: can MCTL remove or materially reduce
standing privileges for governed AI agent executions by composing its existing
identity, decision and credential primitives? The alternative is a bounded
Teleport integration (Machine & Workload Identity / Agentic Identity
Framework), SPIFFE/SPIRE, or a hybrid. DevLoop workloads (Investigator,
Implementer, Reviewer) come first. MCP Platform and Agent Connect
interoperability is optional and second.

This matters because the deployed configuration already shows two postures
side by side. The investigate run gets its mctl-api access through a projected
ServiceAccount token, which mctl-api exchanges for a run token scoped to the
execution (`MCTL_RUN_TOKEN_MODE: enforce`). Implement, run and shepherd pods
and the long-lived Temporal workers still hold a static admin `MCTL_TOKEN`,
static writer bearers and a long-lived model OAuth token. Every "file"
credential sits in a container the model can read
(`platform-gitops/governance/agent-credential-delivery.yaml`). The spike must
measure that gap against upstream options without inventing demand, prices or
entitlements. It must also avoid duplicating the existing owners: #91, #181,
#375, #151, #373, #209, mctl-agents#869/#807 and mctl-gitops#2296/#2288.

## User stories

- AS the platform owner I WANT an evidence-linked comparison of native
  Vault + Kubernetes workload identity + mctl-api run tokens against Teleport
  MWI/AIF, SPIFFE/SPIRE and hybrids SO THAT I can choose a verdict without
  adopting a vendor on positioning alone.
- AS a security reviewer I WANT a current-state matrix covering each agent
  credential: mint, custody, TTL, scope, revocation, enforcement and audit,
  with deployed evidence kept apart from code intent, SO THAT I can see which
  standing privileges actually remain.
- AS an independent reviewer (Claude and Antigravity) I WANT a frozen threat
  model, smallest-pilot design and numerical test plan pinned to one artifact
  revision SO THAT I can challenge duplication, enforcement, revocation,
  licensing, cost, scope and rollback before the owner decides.
- AS an existing owner (mctl-agents#869, mctl-gitops#2296, #375, #181) I WANT
  proven gaps mapped to my existing scope as narrow follow-up candidates SO
  THAT no parallel PAM plane, policy authority or ledger is created.

## Acceptance criteria (EARS)

- WHEN the research artifact is produced THE SYSTEM SHALL include a
  `docs/spikes/agentic-pam-non-human-identity.md` report pinned to the
  `.github` and mctl-gitops commit SHAs it read. It SHALL tag every claim as
  `[CONFIG]` (gitops intent), `[DEPLOYED]` (read-only mctl tool observation),
  `[CODE]` (source read at a pinned SHA), `[UPSTREAM]` (vendor doc, with URL
  and capture date) or `unknown (not observed)`.
- WHEN the current-state matrix lists a credential THE SYSTEM SHALL record its
  principal, tenant, run or attempt binding, target resource, mint and
  custody, TTL and renewal, approval and action scope, revocation, session
  lifetime, enforcement point and audit record. This covers Investigator,
  Implementer, Reviewer, MCP tools, connectors and the claude-remote host
  bridge.
- IF a fact could not be read (mctl-api source, Vault server config, live
  mctl-api settings, reviewer App config) THEN THE SYSTEM SHALL mark it
  `unknown (not observed)` and SHALL NOT treat it as absent or as safe.
- WHEN Teleport is described THE SYSTEM SHALL mark each Agentic Identity
  Framework component as shipped, preview, in progress or not started, as the
  pinned upstream page states it. Each feature SHALL be mapped to its edition,
  Community or Enterprise. Unknown prices and quote-required licensing SHALL be
  recorded as `quote-required`, never as free.
- WHEN a candidate is compared THE SYSTEM SHALL state the incremental coverage
  over the native baseline, failure modes, HA and upgrade burden, CPU, RAM and
  latency estimates labelled as estimates, licensing and TCO, and vendor
  lock-in.
- WHEN the smallest pilot is designed THE SYSTEM SHALL limit it to one
  disposable non-production namespace, one synthetic read-only resource and
  one workload identity. It SHALL require task- or attempt-bound
  authorization, an explicit maximum TTL, credential bytes out of reach of the
  model shell, a narrow audience/resource/action, and no standing privileged
  fallback.
- WHILE the proposal is in research state THE SYSTEM SHALL NOT execute any
  fixture, live probe, credential mint, permission change, trial registration
  or deployment.
- WHEN revocation is specified THE SYSTEM SHALL distinguish revoking a lease
  or credential (new requests denied) from terminating an existing session.
  It SHALL NOT promise immediate revocation without measured proof.
- WHEN the test plan is frozen THE SYSTEM SHALL include every case named in
  the issue: allowed control; expired, revoked, wrong-tenant and
  wrong-workload credentials; approval digest mismatch; revoke between
  approval, dispatch and effect; retry and replay; direct endpoint bypass; a
  compromised shell that tries to read the credential or mint a broader one;
  broker, IdP and downstream outages; active session after revocation;
  missing audit and false attribution; rollback and cleanup. Each case SHALL
  have a numerical proposed limit labelled "proposed, not an agreed SLO" and a
  measurable pass criterion.
- WHEN the recommendation is written THE SYSTEM SHALL choose exactly one
  proposed verdict from REUSE_EXISTING_STACK | EXTEND_NATIVE_PAM |
  ADOPT_TELEPORT_BOUNDED | HYBRID_VAULT_TELEPORT | CREATE_AGENTIC_PAM_EPIC |
  DEFER. Each supporting claim SHALL link to matrix rows. Internal hardening
  SHALL be kept apart from optional enterprise product discovery.
- WHEN a gap is found THE SYSTEM SHALL map it to an existing owner issue as a
  narrow follow-up candidate. It SHALL NOT open new issues or modify existing
  active proposals without an owner decision.
- WHEN the spike is registered THE SYSTEM SHALL add
  `roadmap/spikes/agentic-pam-non-human-identity.yaml` with
  `lifecycle: proposed` and no `decision` block, so that
  `roadmap/scripts/validate.py` passes.
- IF the public artifact would contain secret bytes, raw private logs, token
  values or sensitive host details THEN THE SYSTEM SHALL redact them and keep
  only names, paths and classifications.

## Out of scope

- IdP replacement, reopening #91, SCIM (#374 stays parked).
- A second policy or approval plane, changes to #181 approval semantics,
  revocation/fencing scope held by #375, negative regression owned by #151.
- A universal credential broker, secret migration out of Vault, Vault
  dynamic-secret enablement.
- Production access, privilege expansion, automated approvals, implementer
  runs, merge, release, procurement, Teleport trial or deployment.
- Executing any fixture or pilot. That needs a separate explicit owner GO.
- New epics, services, policy authorities, audit stores or ledgers.
- Changing the in-flight scope of #418, mctl-agents#869/#807 or
  mctl-gitops#2296/#2288. Their current dispositions are only verified.

## Open questions

- The live dispositions of mctl-agents#869, #807, mctl-gitops#2296, #2288,
  mctl-claude-remote#106, api#901 and agents#752 were not read: this run has
  no GitHub issue access. The report must re-check them before review.
- The mctl-api run-token exchange (TTL of the issued run token, revocation
  route, audit row shape) is known only from gitops comments
  (`AGENT_RUN_EXCHANGE_AUDIENCE`, "revokes the result at once" in observe
  mode). The mctl-api source was not read here, so the run-token TTL and
  revocation semantics are `unknown (not observed)`.
- Whether the Reviewer (Agy/Claude formal review App, `docs/plans/agy-formal-reviews.md`)
  uses a GitHub App private key in-pod or a broker is not established here.
- The Vault server's auth methods and secret engines are known only from the
  documentation-only `argo-workflows/config/vault-auth.yaml`. No dynamic
  secrets engine use was found in gitops, but that is not proof of absence on
  the server.
- The proposed numerical limits (TTL 900s, revocation bound 60s and so on)
  are placeholders for the owner to accept or change. They are not agreed
  SLOs.
- Enterprise demand for Agentic PAM is not evidenced. The proposal treats it
  as unknown and does not infer it from vendor positioning.
