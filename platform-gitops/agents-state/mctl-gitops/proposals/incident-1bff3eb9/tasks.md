# Tasks: incident-1bff3eb9

1. [ ] Review services/labs/pelican-proxy-staging values.yaml (env vars, upstream URL, secret references) for any misconfigured field; git history for recent changes.
2. [ ] Verify no change is warranted: if no concrete misconfiguration is found, make no file changes and record that in the PR/notes.
3. [ ] Note for operators (not an implementer action): test the upstream login/token endpoint and check that the staging credentials were not rotated or expired.
