# Mitigate Prometheus CVE-2026-119566 remote_write token leak

## Context
Prometheus through 3.15.1 can leak cloud IAM bearer tokens via remote_write redirects (CVE-2026-119566). Fixed on the 3.16 line (v3.16.0 released 2026-11-04). Note v3.16.0 defaults `--web.external-url` to HTTPS with TLS.

## User stories
- AS a platform operator I WANT the fix rolled out through GitOps SO THAT the platform is not exposed.

## Acceptance criteria (EARS)
- WHEN the deployed Prometheus is <= 3.15.1 and uses remote_write with cloud auth THE SYSTEM SHALL be upgraded to a fixed version.
- WHEN no such remote_write config exists THE SYSTEM SHALL record the finding as not applicable.
- WHEN upgraded THE SYSTEM SHALL keep scraping and alerting working.
- WHILE the rollout is in progress THE SYSTEM SHALL keep tenant `labs` memory usage unchanged.
- IF post-upgrade health checks fail THEN THE SYSTEM SHALL revert to the previous version via git revert.

## Out of scope
- Major-version upgrades and unrelated component bumps.
