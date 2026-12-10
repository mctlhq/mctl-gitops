# Design: incident-beba179d

## Confidence: LOW

## Diagnosis
EdgeClassificationShadowOverdue is a dated reminder, not a workload failure. The edge-classification
shadow window ended on 2026-12-10, and PublicAccessOutage, ServiceOutage and OriginDirectPathFailure
are still routed to the "null" receiver, so they are classified but notify nobody. mctl-agent's llm_diagnosis
skill returned LOW confidence with fixable=false because the AlertManager routing and the window date are not
in a service values.yaml. The 24h history of the three alerts has not been reviewed by this responder, so
whether promotion to telegram is safe is unknown.

## Proposed Fix
Locate the monitoring/alerting config in mctl-gitops that (a) defines the EdgeClassificationShadowOverdue
rule with its expiry date and (b) routes the three alerts to the "null" receiver (search for
"EdgeClassificationShadowOverdue", "mctl.edge.classify" and "OriginDirectPathFailure").
Conservative, reversible option: extend the shadow window date and the matching alert expiry date by a
dated, explicit amount (for example 14 days), with a comment referencing task #3280 item 11. Do NOT change
the receiver from "null" to telegram: that is a policy decision that needs the shadow-period false-positive
review which has not been done.
If the config cannot be found in mctl-gitops, make no change and record that in the PR description.

## Scope
Minimal. Only the window end date and the alert expiry date. Nothing in the incident text asked for any
other change.
