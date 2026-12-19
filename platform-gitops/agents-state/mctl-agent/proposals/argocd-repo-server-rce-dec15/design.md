# Design: argocd-repo-server-rce-dec15

## Current state
mctl-agent (see context/architecture.md) relies on ArgoCD for Application sync and drift detection.

## Proposed solution
Platform team upgrades Argo CD to the patched patch release; mctl-agent only verifies version via status checks and adds a temporary guard flagging PRs that change repo URLs or proxy settings.

## Alternatives
- Network-isolate repo-server only: partial mitigation, kept as interim.
- Wait for CVE IDs: rejected, CVSS 9.9 with public PoC.

## Platform impact
- Migrations: none for agent. Backward compatible.
- Resource impact: rolling restart only; no sustained memory growth, safe for labs.
- Risks: sync disruption during upgrade; mitigate by upgrading off-hours.
