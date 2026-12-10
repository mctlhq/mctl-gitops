# Design: incident-a32d480a

## Confidence: LOW

## Diagnosis
The alert reported an 8.6% MCP tool error rate over the 1h window ending 14:22Z, above the 7.2% fast-burn threshold for the 99.5% SLO. mctl-agent's diagnosis was LOW confidence and not fixable. There was no deploy, config change, crash or OOMKill. Earlier incidents today pointed at flood waits from Telegram (messages.getDialogs) caused by parallel list_dialogs bursts from a single user, which show up as "context deadline exceeded" errors. That is unproven for this window. Current logs (15:00-15:11Z) show only status=ok tool calls, so the burn has most likely subsided and the 1h window is rolling off. No values.yaml field has been identified as the cause. No tenant-supplied text in the incident asked for any change.

## Proposed Fix
No gitops value change is justified by the evidence. The implementer must first verify, and only then act:
1. Check the live alert state for MctlTelegramToolAvailabilityFastBurn. If it has cleared, make no change and record that in the PR or notes.
2. If errors recur, the fix is a code change in the mctl-telegram repo (per-user concurrency limit or flood-wait handling for list_dialogs, a specific error reason instead of "unknown" for deadline-exceeded during flood waits). That is out of scope for mctl-gitops and should be raised as an issue against mctl-telegram rather than guessed here.

## Scope
Minimal. Do not modify resources, image tag or env of labs/mctl-telegram without confirming evidence of the failing tool and cause.
