# Public agents-state notes and internal hostnames

`platform-gitops/agents-state/` is committed to this public repository.
`cwft-mctl-agents-run` writes inbox notes, proposals and the mentor digest
straight to `main`. The mctl-docs researcher skill
(`agents/mctl-docs/.claude/skills/scan-sibling-commits/SKILL.md` in
`mctlhq/mctl-agents`) is what produced notes such as
`agents-state/mctl-docs/inbox/2026-12-19.md`.

## What this repository now refuses

`scripts/validate-agents-state-note-hosts.py` scans inbox and digest notes
and fails when a note names:

- a `*.mctl.ai` host that does not appear elsewhere in this repository;
- a `cluster.local` name;
- an RFC1918 address, including browser forms such as `http://10.1024/`
  and `http://012.0.0.1/`.

The scan fails closed on symlinks under `agents-state/`, including a tenant
directory replaced by a symlink.

The same script runs in `validate-manifests.yml` and, before the direct
push, in `cwft-mctl-agents-run` `commit-and-push`. Proposal files are out
of scope: they are the implementer's contract and already discuss hosts
this GitOps tree publishes.

Git history still contains past mentions. This gate does not rewrite
history.

## What still has to change elsewhere

The durable fix is in `mctlhq/mctl-agents`: the researcher, analyst and
mentor prompts should omit unpublished and cluster-internal hostnames
from notes that land here. Moving inbox and digest notes to a private
repository would also work, and would need matching path changes in the
run workflow. Until that lands, this repository's gate is the backstop.

A red `commit-and-push` after this change means the note named a host
this tree does not publish. Redact the note in the agent output, or
publish the host in GitOps first if it is meant to be public.
