# Tasks: incident-96774098

1. [ ] Search mctl-gitops for the mctl-agents investigate workflow secret wiring and check whether claude-code-oauth-token-2 is mapped (ExternalSecret / env).
2. [ ] If the mapping is absent, add it (key reference only, no secret values); if present or intentionally unset, make no change and note that in the PR.
3. [ ] Verify the change renders correctly and note that issue .github#474 needs a re-trigger after quota reset.
