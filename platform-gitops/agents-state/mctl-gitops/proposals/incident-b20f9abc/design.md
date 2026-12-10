# Design: incident-b20f9abc

## Confidence: LOW

## Diagnosis
Replicas never become available because every pod of labs agent-worker-managed-preview exits with code 1 after the agent API returns "401: invalid credentials". Same root cause as incident 321f9f47-ee70-4cf7-b74a-22baafb47525 (proposal incident-afb47525) and 8fad6a37-4c10-47d2-9b5d-6d5b0bd8d38d (proposal incident-0bd8d38d). This is a duplicate symptom (replica mismatch), not a separate defect.

## Proposed Fix
Apply the same change as proposal incident-afb47525: verify the credential secret reference in platform-gitops/services/labs/agent-worker-managed-preview/values.yaml, fix the reference if wrong, else leave secrets untouched and note that operator rotation is needed, or set replicaCount: 0 if the preview is intentionally idle.

## Scope
Minimal. No independent change beyond proposal incident-afb47525.
