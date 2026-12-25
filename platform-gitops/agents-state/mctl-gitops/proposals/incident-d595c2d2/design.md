# Design: incident-d595c2d2

## Confidence: LOW

## Diagnosis
The alert is a marginal SLO slow-burn signal: the 6h Pool.Borrow() error rate (excluding TTL expirations) was 6.047% against a 6.0% threshold, and the alert text says to file a reliability ticket rather than page. mctl-agent's llm_diagnosis found no evidence of OOMKill, crashloop, bad image tag, recent deploy or quota exhaustion, and rated its own diagnosis LOW with fixable=false. The most recent service logs (last ~5 minutes) show the service healthy, with every tool call status=ok and no borrow errors. The likely cause is residual errors from an earlier burst inside the 6h window (a Telegram FLOOD_WAIT on one user's session was reported on 2026-12-24), which would clear on its own as the window rolls. This is a hypothesis; the Pool.Borrow error-reason breakdown was not available.

## Proposed Fix
No GitOps values change is justified by the evidence. Do not change resources, image tag or env for labs/mctl-telegram.

Optional, only if the alert is still firing after the 6h window has rolled past 2026-12-25T04:36Z and no other cause is found: the implementer should verify, not apply blindly, that the alert rule MctlTelegramSessionBorrowSlowBurn excludes per-session failures that are expected (flood wait, revoked or unauthorized session) from the borrow error numerator. Any change must be made to that rule in mctl-gitops alerting rules, touching only that expression. If the rule cannot be located or already excludes these, make no change and record that in the PR description.

## Scope
Minimal. Only touch the single alert rule if verification supports it; otherwise no change.
