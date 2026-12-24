# Design: incident-ef3450e9

## Confidence: LOW

## Diagnosis
The agent-worker (runner "pa", version 8034fd21b2e8) starts its poll loop against http://labs-mctl-telegram-preview-base-service.labs.svc:8080, is told its pool credential is refused, and exits with code 1 about 10 ms later. Kubernetes restarts it with back-off, hence the crash loop. The refusal is deterministic and comes from the API side. The likely causes are a pool credential that was rotated or revoked on the preview mctl-telegram API, or a worker secret that no longer matches it (stale or wrong Vault path or key). The logs do not show which. This is a credential problem, not a resource or image problem, which is why the crashloop skill did not auto-fix it.

## Proposed Fix
No secret value is to be written to git. In services/labs/agent-worker-pa-preview/values.yaml (and the matching ExternalSecret or Vault key reference), verify that the pool credential reference points at the same Vault path and key that the labs mctl-telegram-preview service uses to validate worker credentials. If the reference is wrong or stale, correct the path or key name only. If the reference is correct, the credential itself needs rotation or re-issue by an operator, and the implementer should make no change and report that.

## Scope
Minimal. Only the secret reference field for the pool credential. Never add or change secret values.
