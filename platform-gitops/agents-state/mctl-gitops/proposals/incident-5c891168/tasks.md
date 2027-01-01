# Tasks: incident-5c891168

1. [ ] Open services/labs/agent-worker-pa-preview/values.yaml and check the pool credential secret reference and API base URL.
2. [ ] Confirm they point at the labs mctl-telegram preview instance; fix the reference if wrong (never write a secret value).
3. [ ] If references are correct, make no change and report that the credential must be re-issued in Vault by the owner.
