# Design: incident-9ef48ca3

## Confidence: LOW

## Diagnosis
The ticket points at prometheus-pushgateway, but that is only the carrier of the canary metric; a values change there would not help. The mctl-telegram service itself is healthy: many other users get status=ok on get_messages, list_dialogs and get_unread_messages, and token refreshes succeed. The canary, running about every 10 minutes (17:00, 17:10), fails on the post-auth steps because its Telegram user (user_id=6462) has "no active session" (reason=no_session) for list_dialogs and get_unread_messages. The canary's OAuth authorize step also ends with callback rejected reason=unknown_state, which is logged at INFO and may be the expected probe behavior. Most likely cause: the canary account's Telegram session expired, was revoked or was never re-established, which needs an operator to re-link it and is not a Helm values problem. This is inferred from logs only; canary metrics (mctl_telegram_canary_step_failure_total) and the canary job's own logs were not available. The earlier MctlTelegramConnectorNoFirstCall incident may share the cause. The canary also sets success=0 on a no_session result, so it cannot tell a dead probe account from a service outage.

## Proposed Fix
No change to prometheus-pushgateway. The canary account re-link is an operator action, not repo-changeable. A repo-level change is still reasonable, subject to verification by the implementer:
- In the mctl-telegram repo, check the canary runbook (docs/runbooks/canary.md) and canary code: report no_session for the canary user as a distinct step failure/reason (for example a separate label value) so the alert text says "canary Telegram session missing, re-link required" and not a generic service failure.
- Document the re-link procedure in the runbook if absent.
Do not alter alert thresholds, silence the alert, or change any secret.

## Scope
Minimal. Only the canary failure labeling and runbook text. If the implementer cannot confirm the cause in the code, make no code change and record that manual re-linking of the canary Telegram session (user_id 6462) is required.
