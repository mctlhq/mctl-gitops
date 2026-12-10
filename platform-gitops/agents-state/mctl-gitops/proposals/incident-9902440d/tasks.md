# Tasks: incident-9902440d

1. [ ] Enumerate the 27 Services in labs and identify stale or duplicate ones (previews, managed workers); remove via gitops if confirmed unused.
2. [ ] If none are removable, locate the labs quota definition in mctl-gitops and raise the services limit by the smallest justified step.
3. [ ] Verify the change looks correct and that limits.memory headroom is noted in the PR description.
