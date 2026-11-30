# Design: incident-95901855

## Confidence: LOW

## Diagnosis
Same failure mode as the sibling incident for workflow mctl-agents-implement-03a9495e, three minutes apart. The primary implement attempt failed and the fallback was skipped because claude-code-oauth-token-2 is not set, so assert-attempt failed both attempts. Likely cause is a Claude usage limit (HTTP 429) on the primary account; the primary log was not fully read. The failed proposal went to needs-triage.

## Proposed Fix
Same as incident-95902036: check that the ExternalSecret / Vault mapping for claude-code-oauth-token-2 exists in mctl-gitops for the mctl-agents implement workflow. Do not write secret values. If the mapping already exists, make no change and note that an operator must populate the token. Treat both incidents as one fix; do not make duplicate changes.

## Scope
Minimal. Only the fallback token secret reference.
