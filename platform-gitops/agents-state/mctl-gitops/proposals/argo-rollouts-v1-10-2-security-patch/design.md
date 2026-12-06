# Design: argo-rollouts-v1-10-2-security-patch

## Current state
Platform is reconciled by ArgoCD via App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
Bump the Rollouts controller pin to v1.10.2 after reading the changelog since the current version and diffing CRDs. Stage in admins first.

## Alternatives
- Stay on current version and rely on mitigations: rejected, leaves known exposure.
- Jump to a newer minor/major: rejected, larger blast radius.

## Platform impact
- Migrations: none beyond version pin change.
- Backward compatibility: patch/minor within current line.
- Resource impact: no change expected; `labs` is near its memory limit, so verify limits are unchanged.
- Risks and mitigations: regressions mitigated by staged sync (admins first) and git-revert rollback.
