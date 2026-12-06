# Design: argocd-v3-6-4-patch

## Current state
Platform is reconciled by ArgoCD via App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
Bump the Argo CD image/chart pin in the bootstrap manifests to v3.6.4 after auditing `resource.selectors` and the Helm release-name rule (see argocd-helm-release-name-validation). Supersedes argocd-v3-6-3-security-patch; coordinate with argocd-repo-server-multi-cve-patch.

## Alternatives
- Stay on current version and rely on mitigations: rejected, leaves known exposure.
- Jump to a newer minor/major: rejected, larger blast radius.

## Platform impact
- Migrations: none beyond version pin change.
- Backward compatibility: patch/minor within current line.
- Resource impact: no change expected; `labs` is near its memory limit, so verify limits are unchanged.
- Risks and mitigations: regressions mitigated by staged sync (admins first) and git-revert rollback.
