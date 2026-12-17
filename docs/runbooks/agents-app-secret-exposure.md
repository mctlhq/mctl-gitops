# mctl-agents App secret exposure

Which workflows can read the raw `AGENTS_APP_PRIVATE_KEY`
signing key, why permission-level narrowing does not close that gap, and
what closes it.

Written for mctlhq/mctl-gitops#1033. Sibling to
`docs/runbooks/github-app-scope-audit.md` (#761) — that audit narrowed
*what the mctl-agents App can do* (its declared permissions); this one is
about a different lever: *who can read the raw key that mints tokens as
that App at all*.

## Update: `AGENTS_APP_ID` is retired (mctlhq/mctl-gitops#1034)

Since 2026-10-18 every `create-github-app-token` call site identifies the
App by its Client ID, read from the org **variable** `AGENTS_APP_CLIENT_ID`,
and the `AGENTS_APP_ID` secret is deleted. A Client ID is public, so the
only credential this runbook is about is `AGENTS_APP_PRIVATE_KEY`. The text
below still names `AGENTS_APP_ID` where it records the original finding;
the actionable steps name the key alone.

## Update: the bump jobs left the App (mctlhq/mctl-agents#470)

`gitops-bump.yaml` and the `bump` job of `release-deploy.yaml` no longer
read `AGENTS_APP_ID` / `AGENTS_APP_PRIVATE_KEY`. They push with a write
deploy key held by the `gitops-bump` environment, which releases it only to
jobs on `main`. Two consequences for the text below, which is kept as the
record of the original finding:

- The in-repo consumer table has two live call sites, not four; the two bump
  rows are marked removed.
- The worst outcome described under "The finding" (a token minted from the
  raw key riding the `main-protection` bypass) only goes away once the
  `mctl-agents` App is taken off that ruleset's bypass list. Until that
  owner-confirmed step is done, the finding stands as written.

## Update: org secret visibility is `selected` (observed 2026-12-16)

`gh api orgs/mctlhq/actions/secrets/AGENTS_APP_PRIVATE_KEY` returns
`visibility: selected`, `updated_at` 2026-11-21. `AGENTS_APP_ID` is gone
(HTTP 404). The selected repository names observed that day are `.github`,
`mctl-academy`, `mctl-agent`, `mctl-agents`, `mctl-alice`, `mctl-api`,
`mctl-claude-remote`, `mctl-coolify-mcp`, `mctl-design`, `mctl-docs`,
`mctl-glovo`, `mctl-portal`, `mctl-telegram`, `mctl-web`,
`pfeifenpatenschaft-backend`, `portfolio` and `seerrsense`.

That set is not the 11-repository baseline in the issue comment.
`mctl-gitops` is not on it. This repository holds a repository Actions
secret of the same name, which is what `.github/workflows/app-key-ratchet.yml`
reads. `projects-mcp` is also absent from the org list and holds its own
repository Actions secret of the same name; its two allowlisted workflows
still reference the key. `pfeifenpatenschaft-backend` is selected, and the
ratchet run the same day observed no workflow reference on its default
branch.

The `mctl-agents` App is not a bypass actor on ruleset `18465404` (re-read
2026-12-16; see `github-app-scope-audit.md`). The `always` bypass is still
class-wide `DeployKey`. The App installation `repository_selection` is still
`all`. A workflow in any selected repository can still mint a token for another
repository, bounded by the App's permission ceiling and the inputs that
workflow writes. Visibility `selected` does not close that. The text below
records the original `ALL` finding; it is not the current visibility.

The ratchet stays report-only. Enforcing mode was not turned on. The
scheduled run on 2026-12-16 (`actions/runs/49871165961`) reported one
finding: `mctl-alice:.github/workflows/release-please.yml` references the
key and is not on the allowlist. That file mints once for `mctl-alice`
(`permission-contents: write`, `permission-pull-requests: write`) and once
for `mctl-gitops` with no `permission-*` inputs. On 2026-12-17 the owner
accepted that reference: the workflow mints for mctl-alice and for
mctl-gitops, and it is allowlisted by owner decision rather than deleted.

Four allowlist rows whose default-branch files no longer reference the key
were removed: `portal-allowlist-dispatch.yml` in `mctl-api`,
`mctl-coolify-mcp`, `mctl-telegram` and `seerrsense`. Each file was read
back and contained no reference and no `secrets: inherit`. `mctl-coolify-mcp`
had no other allowlisted file, so the repository left the allowlist.

## The finding

App-permission narrowing (#761, `docs/runbooks/github-app-scope-audit.md`,
applied 2026-08-13/14) and per-call-site permission scoping (this
proposal's tasks 1-2, below) both operate on the *permissions dimension* of
a minted token. Neither one touches the *secret-visibility* dimension.

`AGENTS_APP_ID` / `AGENTS_APP_PRIVATE_KEY` are org-level GitHub Actions
secrets with visibility `ALL`, set 2026-08-13 — the same week #761 landed.
At that visibility, a workflow in **any** mctlhq repository can read both
secrets and call `actions/create-github-app-token` itself, supplying
whatever `repositories:` / `permission-*` inputs it wants, bounded only by
the App's installed permission ceiling — not by anything this repo's own
workflows declare. A compromised maintainer account, a malicious PR that
slips review in an unrelated repo, or a compromised transitive Action in
any of the 16+ mctlhq repos can mint a token scoped to
`repositories: mctl-gitops` + `permission-contents: write`, which rides
the same `main-protection` ruleset bypass this repo's own
`gitops-bump.yaml` / `release-deploy.yaml` bump jobs rely on to push
straight to `main`.

Narrowing this repo's own `create-github-app-token` calls (tasks 1-2)
reduces the damage *those specific call sites* can do if their own output
leaks — it does nothing about a workflow in some other repo minting its
own, independently-scoped token from the same raw key. Only narrowing
Actions secret visibility from `ALL` to `selected` (issue option 3), or
removing the raw key from callers entirely via a central-mint reusable
workflow (issue option 1), closes that door.

This is the same "declared once, applies to every installation"
limitation that forced the MCTL-App / mctl-agents split documented in
`github-app-scope-audit.md`'s "Why the split is forced, not stylistic"
section, extended one step further: the App's permission ceiling is
irrelevant to who can *read the signing key* in the first place — that is
purely an Actions-secret-visibility question, orthogonal to anything on
the App's settings page.

## In-repo consumers (verified from this clone)

Grep for `AGENTS_APP_PRIVATE_KEY` across
`.github/workflows/` in this clone finds exactly five call sites.

| Consumer | Mints for | `repositories:` | `permission-*` scoping (after this proposal) |
|---|---|---|---|
| `.github/workflows/gitops-bump.yaml`, `bump` job — **removed** (mctlhq/mctl-agents#470) | Used to mint an App token to push a tag bump to `main`; now pushes with the `gitops-bump` environment deploy key | n/a | n/a |
| `.github/workflows/release-deploy.yaml`, `bump` job — **removed** (mctlhq/mctl-agents#470) | Used to mint an App token to push a tag bump to `main`; now pushes with the `gitops-bump` environment deploy key | n/a | n/a |
| `.github/workflows/release-drift.yml:43-52` (`Generate read token` step, `check` job) | Reads release/tag/compare state across every mctlhq source repository via `.github/scripts/release-drift.sh` | none (deliberately unset — needs org-wide read) | `permission-contents: read`, `permission-actions: read`, `permission-metadata: read` — already correctly scoped before this proposal; left untouched |
| `.github/workflows/cloudflare-drift.yml` (`Generate a read token for the private upstreams` step, `drift` job, portal root on `main` only) — **moved** to App `mctl-org-read` (environment `app-org-read`, #1033 stage 5) | Reads `docs/portal-allowlist.json` from the one private upstream in `PRIVATE_OWNERS` (`mctlhq/projects-mcp`), which `raw.githubusercontent.com` cannot serve without a token | `projects-mcp` | `permission-contents: read`, `permission-metadata: read` |
| `.github/workflows/cloudflare-drift.yml` (`Generate a write token for the catalogue PR` step, `land` job, exit 5 on `main` only) — **moved** to App `mctl-gitops-pr` (environment `app-gitops-pr`, #1033 stage 5) | Lets `scripts/portal-catalogue-land.py` put a `catalogue.json` update that cannot widen exposure into a PR (#2416). It does not merge | `mctl-gitops` | `permission-contents: write`, `permission-pull-requests: write` |

`release-drift.yml`'s no-`repositories:`, multi-permission, cross-repo-read
shape is the one call site in this repo that a future single-repo-scoped
central-mint design (option 1, below) cannot serve without modification —
flagged here so that design doesn't silently drop it.

## Externally-reported consumers (unverified from this clone)

Issue #1033 names four additional consumers in repositories not present in
this clone. These are transcribed from the issue, not independently
confirmed.

| Repo | Workflow | Claimed use |
|---|---|---|
| `mctl-telegram` | `release-please.yml` | Dispatches `actions:write` on `mctl-gitops` |
| `mctl-telegram` | `preview-deploy.yml` | Dispatches `actions:write` on `mctl-gitops` |
| `mctl-api` | `release-please.yml` | Dispatches `actions:write` on `mctl-gitops` |
| `mctl-web` | `release-please.yml` | Dispatches `actions:write` on `mctl-gitops` |
| `mctl-agents` | `release-please.yml` | Dispatches `actions:write` on `mctl-gitops` |

**Unverified from this clone.** A human, or a future agent run with
org-wide `gh` access, must confirm or refute this list before it is used
to seed the `selected` visibility allowlist:

```bash
gh api orgs/mctlhq/actions/secrets/AGENTS_APP_PRIVATE_KEY \
  --jq '{visibility, selected_repositories_url}'
for repo in $(gh repo list mctlhq --limit 100 --json name -q '.[].name'); do
  gh api "repos/mctlhq/$repo/contents/.github/workflows" --jq '.[].name' 2>/dev/null \
    | xargs -I{} gh api "repos/mctlhq/$repo/contents/.github/workflows/{}" --jq '.content' 2>/dev/null \
    | base64 -d 2>/dev/null | grep -qE 'secrets\.AGENTS_APP_PRIVATE_KEY' \
    && echo "$repo: mints from AGENTS_APP_PRIVATE_KEY"
done
```

## Remediation options and recommended sequencing

1. **Now, no org-owner action needed** — this proposal's tasks 1-2:
   permission-scope the two under-scoped in-repo call sites
   (`gitops-bump.yaml`, `release-deploy.yaml`) to `permission-contents:
   write` only. **DONE by this commit.** Reduces the blast radius of a
   leak from these two call sites specifically; does not touch secret
   readability.
2. **Next, five-minute org-owner action (issue option 3)**: flip
   the `AGENTS_APP_PRIVATE_KEY` Actions secret visibility
   from `ALL` to `selected`, seeded with the verified consumer list from
   this runbook (in-repo table above, plus the externally-reported table
   once confirmed). Cheapest lever; closes the "any repo can read the key"
   gap directly; independent of the other two options per the issue body.
3. **Follow-up, cross-repo effort (issue option 1)**: a reusable workflow
   in `mctlhq/.github` — the same alignment pattern this repo already uses
   for `claude-review.yml`'s
   `uses: mctlhq/.github/.github/workflows/claude-review.yml@<sha>` — that
   holds the key once and mints per-caller-scoped tokens, removing the raw
   key from every caller including the two hardened by this proposal.
   Recommend filing as a new tracked issue against `mctlhq/.github`.
   `release-drift.yml`'s no-`repositories:`, multi-permission,
   cross-repo-read shape (see table above) is a requirement that design
   must support — a single-repo-scoped design would silently break it.
4. **Deferred, not urgent (issue option 2)**: per-purpose Apps. Requires
   the most new setup (creating a new App is an org-owner UI action, no
   API path — the same constraint #761's App-permission changes hit), and
   the security benefit it would offer is largely subsumed once option 1
   exists.

## Manual follow-up

- Run this runbook's verification commands (above) and update the
  "unverified" table with real findings.
- Flip the `AGENTS_APP_PRIVATE_KEY` org secret visibility
  from `ALL` to `selected`, seeded with the confirmed consumer repo list
  (issue option 3).
- Smoke-test `gitops-bump.yaml`, `release-deploy.yaml`, and
  `release-drift.yml` after narrowing — confirm the `Generate GitHub App
  token` / `Generate read token` steps still succeed and the subsequent
  git operations complete.
- File a tracking issue in `mctlhq/.github` for the central-mint reusable
  workflow (issue option 1), explicitly noting `release-drift.yml`'s
  no-`repositories:`, multi-permission, cross-repo-read shape as a
  requirement the design must support.

## Ratchet (report-only, #1033)

`.github/workflows/app-key-ratchet.yml` runs daily. It reads the git tree of
every non-archived org repository and lists each workflow file that references
`AGENTS_APP_PRIVATE_KEY` or `APP_PRIVATE_KEY`, or uses `secrets: inherit`,
against `scripts/app-key-allowlist.json`.

- A reference outside the allowlist is a **warning** for now (report-only).
- A read that fails, truncates or returns a malformed body fails the run: an
  unobserved repository is unknown, never clean. So does an allowlisted
  repository the token cannot see.
- Adding a consumer means adding it to the allowlist in the same PR; removing
  one leaves a "stale entry" line in the report.
- Run locally (read-only): `GH_TOKEN=$(gh auth token) python3 -I scripts/app-key-ratchet.py`.
  Exit 0 clean, 10 findings, 20 unknown. Enforcing mode is a later stage.
- Not covered yet: org secret visibility and App installation permissions
  (the reader token may lack the permission; see the containment plan).
