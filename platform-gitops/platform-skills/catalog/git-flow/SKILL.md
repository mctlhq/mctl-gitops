---
name: git-flow
description: "Apply a standard non-interactive git workflow for isolated repository changes: create a feature branch, commit cleanly, open a PR, pass the review gate, merge with a merge commit, and optionally create and push a release tag when the task depends on a tagged version. Use when asked to make repository changes and the user expects disciplined git hygiene without interactive git commands."
user-invocable: true
---

# Git Flow

Use a standard non-interactive git flow for repository changes.

## Workflow (mctlhq repos — default)

Every mctlhq repository forbids direct commits to `main`; the git graph must
show the merge-commit pattern, not a flat line.

1. Create or switch to an isolated feature branch for the task
   (`feat/description`, `fix/`, `ci/`, `docs/`, `chore/`).
2. Make the requested changes without reverting unrelated user edits.
3. Stage only the intended files.
4. Create a single clear commit unless the user asked for a different history shape.
5. Push the branch and open a PR: `gh pr create`.
6. Wait for CI and the review gate (Claude review for non-trivial changes;
   0 unaddressed P1/P2 findings).
7. Merge with a merge commit: `gh pr merge <N> --merge --delete-branch`
   (never squash).
8. If the task depends on a versioned release or a platform deploy by repo
   tag, create and push a new git tag after the merge and report the exact
   tag name.

## When the merge is blocked but the checks are green

Read the actual blocker before asking anyone to click anything. "Needs an
approval" is a guess; the rejection text and the branch rules say what it is.

1. Read the rules once per repo:
   `gh api repos/<owner>/<repo>/branches/main/protection --jq '{approvals:.required_pull_request_reviews.required_approving_review_count, code_owners:.required_pull_request_reviews.require_code_owner_reviews, conversations:.required_conversation_resolution.enabled, strict:.required_status_checks.strict, checks:.required_status_checks.contexts}'`
   (also check repository rulesets: `gh api repos/<owner>/<repo>/rules/branches/main`).
2. Typical causes, in the order to check:
   - `conversations: true` and review threads still open. Bot findings below
     P1/P2 that you chose to defer count: list them with GraphQL
     (`pullRequest.reviewThreads { nodes { id isResolved } }`), reply on each
     with why it is deferred, then resolve it (`resolveReviewThread`).
   - `strict: true` and the branch is behind: `gh api -X PUT
     repos/<owner>/<repo>/pulls/<N>/update-branch`, then wait for CI on the
     new head. The reviews bound to the old head do not carry over by themselves.
   - A required check that has not reported yet: `mergeStateStatus` is stale
     for a few seconds after a push, wait for the checks to appear.
   - A real approval requirement (`approvals` above 0 or `code_owners: true`).
     You cannot approve a PR you opened yourself, and a second session that
     shares your token is not a second reviewer. Only then hand the PR to a
     human, with the exact reason.
   Per-repository snapshot of these rules: `references/repo-merge-rules.md`
   (17 of the 21 listed repositories require 1 approval; verify live).
3. Merge with `gh pr merge <N> --merge --delete-branch --match-head-commit <sha>`
   only where the operator's rules allow merging on a green gate. Never use
   `--admin` to get past a blocker you have not identified.
   In a repository with a merge queue (mctl-gitops, ruleset `main-protection`)
   `gh pr merge` is not the way: it goes through auto-merge, which is off
   there, so it fails or does not enqueue. Enqueue instead with the GraphQL
   `enqueuePullRequest` mutation (PR node id from `gh pr view <N> --json id`,
   `expectedHeadOid` = the reviewed head), or run `tools/merge-gitops-pr.sh <N>`.
   The queue merges with a merge commit; wait for the PR to read MERGED, since
   a queued PR can still be removed when its queue checks fail. Never use
   `--admin`.

## Fallback (repos WITHOUT PR infrastructure only)

Only for personal/external repositories that have no CI, no review bot, and no
branch protection (never for mctlhq repos): rebase the feature branch onto
`origin/main`, fast-forward merge it into `main`, and push `main` directly.
If unsure whether a repo qualifies, use the PR workflow.

## Rules

- Prefer non-interactive git commands only.
- Never use destructive commands such as `git reset --hard` unless the user explicitly asked for them.
- If the worktree contains unrelated changes, leave them intact and isolate only the task-specific changes.
- If rebase or merge surfaces a conflict with user changes, stop and resolve carefully rather than discarding anything.
- When a deployment pipeline consumes a repository tag, do not reuse an old tag. Create a fresh tag that points at the intended release commit and push it explicitly.
- If the user only asked for code changes and did not ask for commit/push, do not force the full workflow.
- Tags use semantic versioning without a `v` prefix (`1.3.0`, not `v1.3.0`).

## Expected Result

Report the branch used, the commit created, the PR number and its review
outcome, any tag created, and whether the merge succeeded (or, in the
fallback path, whether rebase, fast-forward merge, and push succeeded).
