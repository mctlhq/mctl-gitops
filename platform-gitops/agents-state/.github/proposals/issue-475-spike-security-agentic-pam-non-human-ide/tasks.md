# Tasks: issue-475-spike-security-agentic-pam-non-human-ide

Research only. A separate, recorded owner GO is required before task 1 starts;
DevLoop approval of this proposal is not that GO. No task pushes, opens a PR,
edits issues, runs probes or fixtures, or changes credentials or permissions.

- [ ] 1. Re-pin evidence: current `main` SHAs of `.github`, mctl-gitops, mctl-api, mctl-agents, mctl-claude-remote; read-only dispositions of #181, #375, #151, #417, #418, mctl-agents#869, #807, #737, #752, mctl-gitops#2296, #2288, mctl-api#901, mctl-claude-remote#106. — DoD: pin table; each disposition dated or `unknown (not observed)`.
- [ ] 2. Fill the evidence matrix (depends on 1), one workload and one credential per row as listed in design.md, plus Reviewer, MCP tool, connector and Vault-auth platform rows. — DoD: every cell has source and tag; Argo sync/health or image tag never used for environment, custody or runtime; private full matrix kept for the owner; public version shows withheld columns.
- [ ] 3. Pinned comparison (depends on 1): Teleport (release, edition, AIF component status, bot attestation, MCP per-tool enforcement, SSH/Kubernetes/database sessions, JIT, ZITADEL SSO, licence), Vault leases and dynamic secrets, SPIRE release and attestation, native baseline. — DoD: exact links and capture dates; `quote-required`/`unknown` where unpublished; estimates labelled.
- [ ] 4. Threat model and pilot design (depends on 2, 3). — DoD: namespace-only setup or full tenant-workflow effect/cleanup list; each arm states where attempt binding, `aar_` grant, intent digest and audit are checked; unproven properties `UNKNOWN`.
- [ ] 5. Freeze test plan P1-P13 (depends on 4). — DoD: operation defined as (intent digest, attempt id, idempotency key); P3a/P3b/P3c separate with named session bound; every case has a numeric limit labelled "proposed, not an agreed SLO".
- [ ] 6. Recommendation (depends on 2-5). — DoD: all six verdicts scored against matrix/comparison rows before one is proposed; internal hardening and enterprise discovery separate; gaps mapped to existing owners; nothing opened or edited.
- [ ] 7. Local report commit (depends on 6): `docs/spikes/agentic-pam-non-human-identity.md`, optional `roadmap/spikes/agentic-pam-non-human-identity.yaml` (`lifecycle: proposed`, `github.issue: {repository: mctlhq/.github, number: 475}`, no `decision`), one `AGENTS.md` "# Spikes" bullet. — DoD: unpushed commit with `Agent:` trailer.
- [ ] 8. Independent review (depends on 7): Claude and Codex each review the whole diff and commit messages at the exact commit SHA, challenging duplication, enforcement, revocation, licensing, cost, scope, rollback and public-content exposure. — DoD: both reviews name the SHA; any edit triggers new reviews; push only after a separate owner GO.

## Tests

- [ ] T1. Roadmap validation in `roadmap/scripts/` and `roadmap/tests/` passes with the spike YAML, if added.
- [ ] T2. Public-content review: no secret values, host or network details, per-workload privilege, custody, reachability or unremediated weakness, alone or combined; a secret-pattern scan is run but is not sufficient.
- [ ] T3. Every `[DEPLOYED]` cell cites a direct observation of that property; every cited path exists at the pinned SHA.
- [ ] T4. Every case of the issue's fourth deliverable maps to P1-P13 with a numeric limit; `UNKNOWN` never reported as PASS.
- [ ] T5. Scope: diff touches only `docs/spikes/`, `roadmap/spikes/` and `AGENTS.md`; no executable fixture.

## Rollback

Nothing runtime changes, so nothing runtime is unwound. Reverting the report
commit removes the report, the spike YAML if added, and the `AGENTS.md`
bullet; it does not touch issues, gitops, Vault, clusters or vendors. Before
push, discarding the local commit is sufficient. Archiving the spike
definition instead of reverting is an owner decision. If a pilot ever runs
under a separate GO, its rollback is P12: delete the namespace, ServiceAccount
and any Teleport or SPIRE registrations (and, only if the tenant workflow was
used, the three Vault policies, three Kubernetes-auth roles and gitops
commits), verified by listing.
