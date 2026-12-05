# Design: prometheus-remote-write-token-leak-patch

## Current state
Platform is reconciled by ArgoCD via App-of-Apps/ApplicationSet (ADR 0001); see context/architecture.md.

## Proposed solution
First scope: confirm Prometheus is templated in this repo, its version and remote_write targets. If affected, bump to the fixed 3.16.x release and verify the external-url/TLS default change; otherwise close as N/A.

## Alternatives
- Stay on current version and rely on mitigations: rejected, leaves known exposure.
- Jump to a newer minor/major: rejected, larger blast radius.

## Platform impact
- Migrations: none beyond version pin change.
- Backward compatibility: patch/minor within current line.
- Resource impact: no change expected; `labs` is near its memory limit, so verify limits are unchanged.
- Risks and mitigations: regressions mitigated by staged sync (admins first) and git-revert rollback.
