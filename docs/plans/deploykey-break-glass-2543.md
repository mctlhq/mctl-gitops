# Temporary narrowed break-glass for the DeployKey bypass

**Status:** Design only, for [mctl-gitops#2543](https://github.com/mctlhq/mctl-gitops/issues/2543), option D. Written 2026-12-17. This document does not change the ruleset, revoke a key, edit a workflow, or edit a Helm chart.

Option D is a temporary narrowed break-glass: scoped, audited, and expiring. It is not a long-lived wildcard, and it is not a choice of options A, B, or C. Those stay open. The end state in #2543 is still to retire the class-wide bypass after a trusted writer exists. This note only fixes the next design step.

## What is in force

Ruleset `18465404` (`main-protection`) is active on `main`. Read on 2026-12-17, its bypass list has two actors:

- `DeployKey`, no actor id, mode `always`. That entry matches every write deploy key, not one named key.
- One `User` actor, mode `pull_request`. This design does not name that actor and does not change it.

Two write deploy keys are on the repository. Both were used after the 2026-11 inventory in the issue:

| Title | Key id | Last used (GitHub, 2026-12-17 read) |
|---|---|---|
| `gitops-bump` | 165489378 | 2026-12-15 |
| `argo-workflows-bot-2026-10` | 166128843 | 2026-12-14 |

Neither key is read-only. The same private-key material is still rendered into every tenant namespace. `platform-gitops/helm-charts/tenant/templates/argo-workflow.yaml` creates an ExternalSecret named `mctl-gitops-deploy-key` in the tenant namespace, from Vault path `platform/argo-workflows/gitops-deploy-key`. Image bumps and workflow commits still push with these keys, and those pushes still rely on the class-wide `DeployKey` bypass.

The `mctl-agents` App is not a bypass actor on this ruleset. It stays off that list. An App token the agents can mint must not regain a bypass of `main`.

## Next step

A later, separately approved change may replace the class-wide `DeployKey` entry with a temporary bypass limited to the two key ids above, with an explicit expiry and an audit record of who approved the window. A write key created after that change would not inherit the bypass. That change is not this document, and it is not authorized by writing this document down.

Until that change is designed against a fresh ruleset read and approved on its own, the live control stays as it is.

Held fixed for that later change:

- Do not revoke `gitops-bump` or `argo-workflows-bot-2026-10`. Both were used on 2026-12-15 and 2026-12-14, and the tenant chart still renders the same material into every tenant namespace.
- Do not put the `mctl-agents` App back on the bypass actors of ruleset `18465404`.
- Do not remove the wildcard `DeployKey` entry while image bumps and workflow commits still depend on it. Naming the two keys in prose does not narrow the live rule; `actor_id` null still matches every write deploy key.
- Do not shrink or relocate the tenant ExternalSecret in the same step. Where the material is mounted is a separate question from which GitHub key may skip review.

#2528 stays an independent release hold. Closing or designing #2543 does not lift it.
