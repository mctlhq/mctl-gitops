# Design: incident-0bd8d38d

## Confidence: LOW

## Diagnosis
Two ReplicaSets of labs agent-worker-managed-preview (pods 57b4fc967d and 6d8c8f7df8, running different worker versions) both crash-loop because the worker receives "401: invalid credentials" from http://labs-mctl-telegram-preview-base-service:8080/api/agent/v1 and exits with code 1. The rollout never completes, hence "rollout not progressing". The crashloop skill correctly saw the cause but cannot change credentials. Same root cause as incident 321f9f47-ee70-4cf7-b74a-22baafb47525 (proposal incident-afb47525); the two proposals should be applied as one change.

## Proposed Fix
See proposal incident-afb47525. In platform-gitops/services/labs/agent-worker-managed-preview/values.yaml verify the credential secret reference; correct it if wrong; otherwise do not change secrets and, if the preview is idle by intent, set replicaCount: 0. Having two ReplicaSets also indicates a stuck rollout: after the credential fix, the older ReplicaSet will be retired by the normal rollout.

## Scope
Minimal. Only the credential reference or replica count of this preview service.
