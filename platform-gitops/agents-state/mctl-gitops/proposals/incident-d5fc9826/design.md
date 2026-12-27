# Design: incident-d5fc9826

## Confidence: LOW

## Diagnosis
The alert reports a Pool.Borrow() error rate of 14.66% over 1h, barely above the 14.4% fast-burn threshold for a 99% objective. mctl-agent's analysis (llm_diagnosis, LOW confidence, fixable=false) could not identify a cause. The audit log shows no deploys or config changes near the alert time, and the labs ResourceQuota is not exhausted. Independent review of the service's last 50 log lines (01:03Z to 01:11Z, about 50 minutes after the alert began) shows only successful tool calls and normal OAuth refreshes, with no Pool.Borrow errors, no restarts, and no upstream MTProto errors. The condition appears to have been transient or to have recovered. Prior alerts on 2026-12-25/26 were attributed to upstream Telegram/MTProto errors ("No workers running", RPC_CALL_FAIL), which is a hypothesis only. No config or code defect has been identified.

## Proposed Fix
No change to apply on current evidence. The implementer should first verify before changing anything:
1. Check whether MctlTelegramSessionBorrowFastBurn is still firing; if not, make no change.
2. Review the alert expression in the mctl-telegram SLO rules (alertgroup mctl-telegram-slo-burn) for whether the 14.4x/1h fast-burn window is too sensitive against a recurring, upstream-driven baseline error rate. Only if the alert is shown to flap around the threshold with no user-visible impact, consider requiring a longer `for:` duration or a paired 5m window. Do not weaken the SLO otherwise.
3. If a code-level cause is suspected (distinguishing pool exhaustion, session revoked, connect timeout), that needs richer Pool.Borrow error-type logging or metrics in mctl-telegram and is out of scope here.

## Scope
Minimal. Only touch the single alert rule for this alert, and only if verification in step 2 supports it. Otherwise make no change and close the task.
