# Tasks: incident-95902036

1. [ ] Locate where the mctl-agents implement workflow references claude-code-oauth-token-2 in mctl-gitops.
2. [ ] Confirm the ExternalSecret maps the Vault key for token-2; add the mapping only if it is missing (no secret values).
3. [ ] If nothing is missing, make no change and state in the PR that an operator must populate token-2 in Vault.
