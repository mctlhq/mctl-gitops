# Design: argocd-kev-settings-disclosure-audit

## Current state
Argo CD and Argo Workflows are deployed from this repo via the App-of-Apps pattern (see context/architecture.md, ADR 0001). Pinned versions are set in Helm values under platform-gitops/.

## Proposed solution
CVE-2024-37152 (unauthenticated settings disclosure) entered CISA KEV on 16 Dec; CVE-2026-159580 affects the ApplicationSet controller on v2.8-2.10 only. Verify the pinned versions, map each CVE to the fixed release, fold the bump into the already-proposed patch rollouts (argocd-v3-6-7-rce-patch, argo-workflows-4-1-8-upgrade-prereqs), and add config mitigations where relevant. No new components.

## Alternatives
- Wait for the next scheduled upgrade: rejected, public PoCs/KEV listing.
- Jump to a newer minor/major: rejected, the Argo 3.7.10 lesson says patch-level only.

## Platform impact
- Migrations: none beyond the referenced patch rollouts.
- Backward compatibility: patch-level only.
- Resource impact: none; no change to `labs` memory usage.
- Risks: workflow/ArgoCD restarts during rollout; mitigate by syncing admins first and keeping git revert ready.
