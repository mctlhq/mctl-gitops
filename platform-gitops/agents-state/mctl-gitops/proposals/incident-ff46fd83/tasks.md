# Tasks: incident-ff46fd83

1. [ ] Open platform-gitops/services/labs/libertex-predictions/values.yaml and read the current resources.limits.cpu and resources.requests.cpu.
2. [ ] Raise resources.limits.cpu modestly (about 2x current, or 500m minimum); keep it at or above requests.cpu.
3. [ ] Verify the diff touches only that field and the YAML is valid.
