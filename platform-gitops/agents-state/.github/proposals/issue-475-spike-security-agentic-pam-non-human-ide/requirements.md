# Agentic PAM and Non-Human Identity spike, revision 2: evidence method, comparison and frozen test plan for zero standing privileges (Teleport vs native MCTL)

## Context

mctlhq/.github#475 asks whether MCTL can remove or materially reduce standing
privileges for governed AI agent executions by composing its existing identity,
decision and credential primitives (ZITADEL and mctl-api canonical principals,
Kubernetes projected ServiceAccount tokens, the mctl-api run-token exchange,
Vault, GitHub App installation tokens, `aar_` approval grants), or whether a
bounded Teleport integration (Machine & Workload Identity, Agentic Identity
Framework), SPIFFE/SPIRE or a hybrid is justified. DevLoop workloads
(Investigator, Implementer, Reviewer) come first; MCP Platform and Agent Connect
interoperability is optional and is assessed separately as enterprise product
discovery. Enterprise demand is not inferred from vendor positioning.

This is revision 2. The owner's GO_RESEARCH revision 2 (2026-12-13) replaces
the 2026-12-09 authorization and corrects the first proposal: the evidence
matrix must keep one workload and one credential per row; Argo sync/health and
image tags do not prove effective environment, custody or runtime behaviour;
sensitive values (privilege levels, credential custody or reachability,
unremediated weaknesses) must not be published, so this proposal defines the
matrix and method and withholds the values; all six verdicts stay open; the
pilot must not use the tenant-creation workflow without listing its side
effects; every pilot arm must say where attempt binding, approval intent digest
and audit are checked; the test plan needs separate revocation limits and a
definition of "one operation". The verdict is the owner's. This proposal stops
at `proposed`, and approving it through DevLoop is not a way to accept the
research.

## User stories

- AS the platform owner I WANT a method-level evidence matrix and a pinned,
  edition-aware comparison of native MCTL primitives against Teleport,
  Vault dynamic leases, SPIFFE/SPIRE and hybrids SO THAT I can choose one of
  six verdicts on evidence, not on vendor positioning.
- AS a security reviewer I WANT each workload and credential on its own row,
  with each cell sourced and tagged by evidence class, SO THAT config intent
  is never mistaken for deployed behaviour and unobserved facts stay
  `unknown (not observed)`.
- AS an independent reviewer (Claude and Codex) I WANT a frozen threat model,
  pilot design and numerical test plan pinned to an exact commit SHA and
  content digest SO THAT I can challenge duplication, enforcement,
  revocation, licensing, cost, scope and rollback before the owner verdict.
- AS an existing owner (#181, #375, #151, #417, #418, mctl-agents#869/#807,
  mctl-gitops#2296/#2288, mctl-claude-remote#106, #451/#393/#236, #453) I
  WANT proven gaps mapped to my scope as narrow follow-up candidates SO THAT
  no parallel PAM plane, policy authority, broker or ledger appears.

## Acceptance criteria (EARS)

### Evidence matrix
- WHEN the evidence matrix is defined THE SYSTEM SHALL use exactly one
  workload and one credential per row and SHALL NOT merge workloads whose
  secret declarations differ (for example `run-implementer`, `run-shepherd`
  and `run-incident-responder` are separate rows even when they declare a
  credential of the same name).
- WHEN a matrix row is filled THE SYSTEM SHALL record, per column, its source
  (repository, commit SHA, path and line, or the read-only tool call) and one
  evidence tag: `[CONFIG]` (gitops or code intent), `[CODE]` (source at a
  pinned SHA), `[DEPLOYED]` (directly observed runtime fact), `[UPSTREAM]`
  (vendor document, URL, release and capture date) or `unknown (not
  observed)`.
- IF the only deployed evidence for a row is Argo CD sync/health or an image
  tag THEN THE SYSTEM SHALL record effective environment, credential custody
  and runtime behaviour as `unknown (not observed)`.
- IF a source cannot be read THEN THE SYSTEM SHALL record `unknown (not
  observed)` and SHALL NOT treat it as absent or safe.
- WHILE an artifact is public THE SYSTEM SHALL NOT publish secret values,
  private logs, host or network details, per-workload privilege levels,
  credential custody or reachability, or unremediated weaknesses, alone or in
  combination; it SHALL state "withheld under the public-content rule" where
  detail is withheld.

### Comparison
- WHEN an upstream product is compared THE SYSTEM SHALL pin the release and
  edition with exact links and capture date for: Teleport Agentic Identity
  Framework (each component marked shipped, preview, in progress or not
  started as the page states), Machine & Workload ID, bot join/attestation
  methods, MCP access per-tool enforcement, SSH, Kubernetes and database
  session recording and termination, JIT access requests, OIDC/SAML SSO with
  ZITADEL, licence terms; Vault leases, dynamic secrets and revocation;
  SPIRE server/agent release, node and workload attestation and SVID
  rotation.
- IF a price, entitlement or licence eligibility is not published THEN THE
  SYSTEM SHALL record `quote-required` or `unknown`, never free.
- WHEN a candidate is evaluated THE SYSTEM SHALL state its incremental
  coverage over the native baseline, failure modes, HA and upgrade burden,
  CPU/RAM/latency (labelled estimate unless measured), licence and TCO, and
  lock-in.

### Pilot design (design only)
- WHEN the pilot is designed THE SYSTEM SHALL limit it to one disposable
  non-production namespace created without `wft-create-tenant`, one synthetic
  read-only resource and one workload identity, with no standing privileged
  fallback.
- IF a pilot setup step uses any workflow that creates Vault policies, Vault
  auth roles, tenant files or RBAC commits THEN THE SYSTEM SHALL list every
  such effect and its cleanup step.
- WHEN a pilot arm is described THE SYSTEM SHALL state where attempt binding,
  the approval intent digest and audit are checked, SHALL treat `aar_` as the
  grant identifier and the intent digest as a separate field, and SHALL mark
  every unproven property `UNKNOWN`.
- WHILE no separate owner GO exists THE SYSTEM SHALL NOT execute any fixture,
  probe, credential mint, permission change, trial registration, procurement
  or deployment.

### Test plan
- WHEN the test plan is frozen THE SYSTEM SHALL cover every case in the
  issue's fourth deliverable and SHALL give each case a numeric limit
  labelled "proposed, not an agreed SLO" and a measurable pass criterion.
- WHEN revocation is tested THE SYSTEM SHALL set separate limits for (a) a new
  operation started after revoke, (b) an operation already in flight at
  revoke, and (c) an already open session, and SHALL name the session bound.
- WHEN retry and replay are tested THE SYSTEM SHALL define one operation as
  one (intent digest, attempt id, idempotency key) tuple, so that repeated
  allowed calls with distinct keys are separate operations and a replay of the
  same tuple yields at most one effect.
- IF a result is `UNKNOWN` THEN THE SYSTEM SHALL report it as `UNKNOWN`, never
  as PASS and never as a substitute for the limit.

### Recommendation and governance
- WHEN the recommendation is drafted THE SYSTEM SHALL keep all six verdicts
  (REUSE_EXISTING_STACK, EXTEND_NATIVE_PAM, ADOPT_TELEPORT_BOUNDED,
  HYBRID_VAULT_TELEPORT, CREATE_AGENTIC_PAM_EPIC, DEFER) open until the matrix
  and comparison support one, and SHALL assess enterprise product discovery
  separately from internal hardening.
- WHEN a gap is found THE SYSTEM SHALL map it to an existing owner as a narrow
  follow-up candidate and SHALL NOT open issues, edit issues or edit other
  active proposals.
- WHEN a spike definition is drafted THE SYSTEM SHALL express `github.issue`
  as `{repository: mctlhq/.github, number: 475}`, use `lifecycle: proposed`
  and carry no `decision` block.
- WHEN a report is produced THE SYSTEM SHALL keep it as a local, unpushed
  commit until Claude and Codex have reviewed the whole diff and commit
  messages at its exact SHA and the owner has given a separate GO to push.

## Out of scope

- IdP replacement, reopening #91, SCIM (#374 stays parked).
- A second policy or approval plane, changes to #181 semantics, #375's
  revocation/fencing scope, #151 negative regression, #418 in-flight scope.
- A universal credential broker by default, secret migration, any new
  standalone epic, service, policy authority, audit store or ledger.
- Approving this or the previous proposal; implementer runs, merge, release.
- A report or spike PR, issue changes, new issues, the intake label.
- Live probes, executable fixtures, pilots, credential or permission changes,
  procurement, trial registration, deployment, production access.
- Publishing per-workload privilege levels, custody, reachability or
  unremediated weaknesses.

## Open questions

- DevLoop approval starts the implementer on `tasks.md`, which pushes a branch
  and opens a PR, while the owner requires a local unpushed commit and a
  separate GO to push. This proposal therefore must not be approved through
  DevLoop; how the owner records acceptance of research is the owner's call.
- Live dispositions of mctl-agents#869, #807, #737, mctl-gitops#2296, #2288,
  mctl-claude-remote#106, mctl-api#901, mctl-agents#752, #181, #375, #417 and
  #418 were not read (no GitHub issue access in this run): `unknown (not
  observed)`.
- mctl-api, mctl-agents and mctl-claude-remote source were not read. Run-token
  TTL, revocation route and audit row shape are `unknown (not observed)`.
- Vault server auth mounts and engines are known only from documentation-style
  gitops files; server state is `unknown (not observed)`.
- Teleport release/edition and licence eligibility were not re-captured in
  this run; the comparison task pins them.
- Proposed numeric limits are placeholders for the owner, not agreed SLOs.
- Enterprise demand is not evidenced and is treated as unknown.
