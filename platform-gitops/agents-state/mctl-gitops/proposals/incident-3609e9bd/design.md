# Design: incident-3609e9bd

## Confidence: LOW

## Diagnosis
The workload itself is healthy: the Deployment pod is Running, Ready, 0 restarts, and serves MCP traffic normally. ArgoCD reports the app Degraded solely because of the child CronJob labs-mctl-telegram-canary (defined in extraObjects in platform-gitops/services/labs/mctl-telegram/values.yaml, schedule "*/10 * * * *", backoffLimit 0, activeDeadlineSeconds 120). Each run since at least 16:20 UTC has ended in a Failed Job (BackoffLimitExceeded); the pods start and the container runs, so this is not an image pull, scheduling or quota problem. The canary exits non-zero when a probe check fails (see the values.yaml comment on backoffLimit). The canary pod's own stdout is not available through the log tools (the Loki query only returns the long-lived service pod), so the exact failing check could not be identified. Server-side the canary login-path probe produces "callback request rejected reason=unknown_state probe=canary", which may be the expected negative probe result and is not itself proof of failure. The previous skill (argocd_sync_failed) also could not name a cause. No incident text asked for any change.

## Proposed Fix
Verify before applying. Do not change anything blindly.
1. Obtain the canary pod output for a recent failed Job (labs-mctl-telegram-canary-*, kubectl logs or the failed Job's pod) and identify which check exits non-zero (OAuth metadata, list_dialogs, get_unread_messages, or the login-path probe).
2. If the failing check is the canary account's MTProto session (8745115872 has no active session, i.e. list_dialogs/get_unread_messages return no_session), the fix is operational: re-seed the session with in-pod mctl-telegram-login. That is not a gitops change; record it in the PR description and make no values change.
3. If the failure is a canary code or config defect (e.g. CANARY_LOGIN_PATH probe now failing on 0.162.4), the fix belongs in mctl-telegram; in gitops, the only candidate field is env CANARY_LOGIN_PATH in values.yaml under the labs-mctl-telegram-canary CronJob (current "true"). Only set it to "false" as a temporary mitigation if step 1 shows the login-path probe is the failing check.

## Scope
Minimal. Only the labs/mctl-telegram canary CronJob block; no change to the Deployment, ingress, secrets or auth settings.
