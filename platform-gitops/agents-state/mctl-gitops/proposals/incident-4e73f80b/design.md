# Design: incident-4e73f80b

## Confidence: LOW

## Diagnosis
The HighToolLatency alert fired at 2026-12-26T10:54Z because 15.69% of send_message:sent calls over the last hour took longer than 5s, with calls explained by Telegram FLOOD_WAIT already subtracted. mctl-agent's diagnosis (LOW confidence, fixable=false) found no recent deploy, no labs quota exhaustion, and no OOM or crash evidence. Independent log review at 12:11Z shows the service healthy: all tool calls report status=ok and there are no reconnect, migrate or MTProto errors. The likely cause is upstream MTProto round-trip latency or DC behavior, which is not controllable through GitOps values. A related pattern of mctl-telegram latency and error alerts occurred on 2026-12-25 and auto-resolved. The alert may also have cleared by itself as the 1h window rolled forward.

## Proposed Fix
No GitOps change is justified by the available evidence. Do not change resources, image tags or env values speculatively. The one candidate worth checking is the CPU limit for labs/mctl-telegram in platform-gitops/services/labs/mctl-telegram/values.yaml: raise it only if the implementer finds actual CPU throttling for this pod. Note labs limits.memory is about 88% of quota (14080Mi of 16Gi), so any limit increase must stay within quota.

## Scope
Minimal. If no throttling or other config-level cause is confirmed, make no change and report that in the PR/notes. Any deeper investigation of MTProto client behavior (pooling, reconnects, timeouts) belongs in a separate reliability ticket against mctl-telegram.
