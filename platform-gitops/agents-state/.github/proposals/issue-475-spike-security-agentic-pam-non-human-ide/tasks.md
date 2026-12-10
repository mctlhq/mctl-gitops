# Tasks: issue-475-spike-security-agentic-pam-non-human-ide

- [ ] 1. Re-pin evidence. Record the current `main` SHAs of `.github`, mctl-gitops, mctl-api and mctl-agents. Re-check the dispositions of mctl-agents#869, #807, #737, mctl-gitops#2296, #2288, mctl-claude-remote#106, mctl-api#901, mctl-agents#752, #181, #375, #417 and #418, read-only. — DoD: a pin table in the report; every disposition dated or marked `unknown (not observed)`.
- [ ] 2. Build the current-state evidence matrix (depends on 1). Start from `governance/agent-credential-delivery.yaml`, `cwft-mctl-agents-{investigate,implement,run,shepherd,scout,reconcile}.yaml`, `argo-workflows/config/{sa-and-rbac,vault-auth}.yaml`, `services/admins/mctl-agents-worker*/values.yaml`, `services/labs/claude-remote/values.yaml` and the mctl-api run-token exchange source (`/api/v1/agent-run-tokens/exchange`). Cover Investigator, Implementer, Reviewer, MCP tools, connectors and host bridge, with the columns from requirements.md. — DoD: every row tagged `[CONFIG]`, `[DEPLOYED]`, `[CODE]` or `unknown`; no secret bytes or host details.
- [ ] 3. Upstream comparison (depends on 1). Re-capture the nine primary-source URLs from the issue with capture date and any version string. Mark AIF components as shipped, preview, in progress or not started. Map Community versus Enterprise. Record licence terms; price is `quote-required` where unknown. Compare native baseline, Vault dynamic leases, SPIFFE/SPIRE, Teleport Community, Teleport Enterprise and hybrid. — DoD: S3 table complete; estimates labelled; no invented prices or entitlements.
- [ ] 4. Threat model and smallest-pilot design (depends on 2, 3). — DoD: S4 covers the broker-sidecar custody boundary, task/attempt plus `aar_` binding, max TTL 900s (proposed), no `MCTL_TOKEN` fallback, audit join on `we_`/`aar_`/trace id in existing `audit_events`, and revocation kept apart from session termination.
- [ ] 5. Freeze the test plan P1-P13 with proposed numerical limits and pass criteria (depends on 4). — DoD: every case from the issue present; limits labelled "proposed, not an agreed SLO"; UNKNOWN allowed and never relabelled PASS.
- [ ] 6. Revocation worksheet (depends on 2). — DoD: reuses the `docs/spikes/enterprise-identity.md` worksheet shape for each enabled path, with ENABLED, EXCLUDED_BY_SCOPE or UNKNOWN.
- [ ] 7. Recommendation and owner mapping (depends on 2-6). — DoD: exactly one proposed verdict (provisional: REUSE_EXISTING_STACK, alternate EXTEND_NATIVE_PAM); every claim links to matrix rows; internal hardening kept apart from enterprise product discovery; each gap mapped to an existing owner as a narrow follow-up candidate; no issues opened.
- [ ] 8. Write `docs/spikes/agentic-pam-non-human-identity.md`, `roadmap/spikes/agentic-pam-non-human-identity.yaml` (`lifecycle: proposed`, six outcomes, `evidence.report`, no `decision`) and one `AGENTS.md` "# Spikes" bullet (depends on 7). — DoD: files present in one `.github` PR; commits carry the `Agent:` trailer.
- [ ] 9. Request independent review (Claude and Antigravity) against the exact PR head SHA (depends on 8). — DoD: review covers duplication, enforcement, revocation, licensing, cost, scope and rollback; findings answered; no approval or merge by the agent.

## Tests

- [ ] T1. `python roadmap/scripts/validate.py` and `pytest roadmap/tests/test_validate_spike.py` pass with the new spike YAML.
- [ ] T2. A secret-shape scan of the report (for example `ghp_`, `ghs_`, `-----BEGIN`, `eyJ`, IPv4 literals) returns no matches.
- [ ] T3. Consistency check: every `[DEPLOYED]` claim cites a named read-only tool call, and every gitops path cited exists at the pinned SHA.
- [ ] T4. Test-plan completeness: the issue's 4th deliverable list maps 1:1 onto P1-P13; each case has a numeric bound or an explicit UNKNOWN.
- [ ] T5. Scope check: the diff touches only `docs/spikes/`, `roadmap/spikes/` and `AGENTS.md`; no executable fixture is added.

## Rollback

Research only. Revert the `.github` PR (report, spike YAML, `AGENTS.md`
bullet). No credential, gitops, cluster, Vault or vendor state is changed, so
there is nothing to unwind at runtime. If the spike is abandoned, set the spike
YAML to `lifecycle: archived` instead of deleting it, so the decision history
stays readable.
