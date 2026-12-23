# Design: incident-20e31694

## Confidence: LOW

## Diagnosis
TargetDown reports 100 percent of targets down for labs-agent-worker-pa-preview-base-service. The service logs show its only pod crash looping on "pool credential refused" (see incident ef3450e9). A pod that exits within milliseconds of starting is never ready and cannot be scraped, so this alert is a consequence of the crash loop. The earlier mctl-agent analysis could not see the pod logs and listed several guesses (wrong metrics port, ServiceMonitor mismatch, orphaned preview). The logs make the crash loop the evidenced cause; the other guesses are not supported. The service listens on health_addr :8080, so no port mismatch is visible.

## Proposed Fix
No separate change. Resolve with incident ef3450e9. If that fix is applied and the pod runs but the target is still down, then check the ServiceMonitor port name and selector for this service.

## Scope
Minimal. No file change expected.
