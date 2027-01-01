# Design: incident-8ccd0de0

## Confidence: LOW

## Diagnosis
This is a duplicate symptom of the crash loop in incident ef3450e9 (same pod labs-agent-worker-pa-preview-base-service-c468b46d-dq9nm). The pod never becomes ready because the worker starts, the API at labs-mctl-telegram-preview-base-service refuses its pool credential, and the process exits 1. The replica mismatch is a consequence, not a separate fault. The crashloop skill classed it as not auto-fixable because the cause is a credential, not a resource or image setting.

## Proposed Fix
Do not open a separate change. Resolve together with incident ef3450e9. See that proposal: confirm the worker's pool credential secret reference in services/labs/agent-worker-pa-preview/values.yaml matches the credential the mctl-telegram-preview API accepts. Do not create or write any secret value in git.

## Scope
Minimal. No file change expected beyond what the ef3450e9 proposal identifies.
