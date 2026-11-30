# Design: incident-95902036

## Confidence: LOW

## Diagnosis
The implement workflow failed in the run-implementer step on the primary Claude account. The fallback path was then skipped because the secret key claude-code-oauth-token-2 is not set, so assert-attempt failed both attempts. The most likely trigger is a Claude five_hour/seven_day usage limit (HTTP 429) on the primary account; the exact first error is in a large primary run-implementer log that could not be fully read. The failed proposal was moved to needs-triage by the workflow. The missing fallback token is a secret/config gap, not something a code change in this repository can create.

## Proposed Fix
Verify in mctl-gitops how the mctl-agents implement CronWorkflow/ClusterWorkflowTemplate references claude-code-oauth-token-2 (an ExternalSecret / Vault key). If the reference is optional or the ExternalSecret entry is absent, make sure the ExternalSecret maps the Vault key for token-2 so the fallback is available once the operator populates it. Do NOT write any secret value. If no config gap exists, record in the PR description that an operator must populate token-2 in Vault and that the failure was a usage-limit event; make no other change.

## Scope
Minimal. Only the secret reference for the fallback token. Do not alter other agent settings. The proposals for issues 1446 and 1476 sit in needs-triage and need operator-reviewed re-acceptance after the token is available.
