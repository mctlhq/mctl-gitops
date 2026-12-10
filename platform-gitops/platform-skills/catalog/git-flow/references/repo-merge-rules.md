# Merge rules per mctlhq repository (snapshot 2026-12-02)

One public repository is left out of the table on purpose: a repository guard
refuses its name in this reconciled path. Read its rules live.

Effective values for the default branch, the strictest of classic branch
protection and repository rulesets. A snapshot drifts: re-derive it with the
command at the bottom before relying on a row, and treat the repository's live
rules as the truth.

| Repository | Approvals | Code owner | Thread resolution | Strict checks | Required checks | Source |
|---|---|---|---|---|---|---|
| mctl-gitops | 1 | no | no | no | 3 | classic+ruleset |
| .github | 0 | no | no | no | 1 | classic |
| mctl-agents | 1 | yes | no | no | 4 | classic+ruleset |
| mctl-telegram | 0 | no | yes | yes | 3 | classic |
| mctl-academy | 1 | no | no | no | 0 | classic |
| mctl-design | 1 | no | no | no | 1 | classic+ruleset |
| mctl-getmatch | 0 | no | no | no | 0 | none |
| mctl-api | 1 | no | no | no | 3 | classic+ruleset |
| mctl-agent | 1 | no | no | no | 2 | classic+ruleset |
| mctl-web | 1 | no | no | no | 1 | classic+ruleset |
| mctl-alice | 1 | no | no | no | 1 | ruleset |
| portfolio | 1 | no | no | no | 1 | ruleset |
| mctl-coolify-mcp | 0 | no | no | no | 4 | ruleset |
| mctl-claude-remote | 1 | no | no | no | 1 | classic+ruleset |
| mctl-pairdesk | 1 | no | no | no | 2 | classic+ruleset |
| mctl-docs | 1 | no | no | no | 1 | classic+ruleset |
| mctl-portal | 1 | no | no | no | 3 | classic+ruleset |
| mctl-loyalty | 1 | no | no | no | 0 | classic |
| seerrsense | 1 | no | no | no | 1 | ruleset |
| bridge-step0-sandbox | 1 | no | no | no | 1 | ruleset |
| newton-mcp-gateway | 1 | no | no | no | 2 | ruleset |

What the table does and does not say:

- **Unknown is not "none".** Private repositories on the free plan answer
  "Upgrade to GitHub Pro" for both branch protection and rulesets, so their
  rules could not be observed and are left out. Do not read their absence as
  "unprotected".
- **Bypass actors are not shown.** A ruleset can let an actor skip the pull
  request rule (for example a deploy key for bot bumps). Read
  `gh api repos/<owner>/<repo>/rulesets/<id> --jq .bypass_actors` before
  concluding anything about who can merge.
- **Where approvals is 1, the approval is real.** A PR you opened yourself
  cannot be approved by you, and a second session using the same GitHub
  account is not an independent reviewer. Hand those to a human, or to an
  identity that did not author the PR, with the exact reason.
- **Thread resolution is on only where the table says so** (at the time of
  the snapshot, mctl-telegram). There, open bot threads block a PR whose
  checks are all green and that needs no approval.
- "Required checks" adds the classic contexts to the ruleset entries and may
  count a check twice when both name it.

Re-derive (read-only; a failed read is an error, never an empty answer):

```
gh api repos/mctlhq/<repo>/branches/main/protection \
  --jq '{approvals:.required_pull_request_reviews.required_approving_review_count, codeowners:.required_pull_request_reviews.require_code_owner_reviews, conversations:.required_conversation_resolution.enabled, strict:.required_status_checks.strict, checks:.required_status_checks.contexts}'
gh api repos/mctlhq/<repo>/rules/branches/main \
  --jq '[.[] | {type, parameters}]'
```

A 404 "Branch not protected" on the first call only means there is no classic
protection; the second call still has to be read.
