# Design: devloop-approvals-guide

version-status: unverified, see commit SHA

## Source commits
- mctl-api:c334d9c — feat(approvals): decide a DevLoop from a link that names its content
- mctl-api:909da92 — feat(devloop): stage advisory proposal review in observe mode
- mctl-api:a037696 — fix(ui): readable requester and expiry on the approval pages
- mctl-portal:a1967d4 — feat(proposals): link a waiting proposal to its approval page
- Related: mctl-portal:1baa483, c35ed02, 24ce7bc, 80cd4e2

## Current state of documentation
Page is missing. No docs.mctl.ai page covers DevLoop, approvals, or the decide page. Propose a new page `docs/guides/devloop-approvals.md` and a one-line pointer in `docs/platform/components.md` (portal entry).

## Proposed solution
Create `docs/guides/devloop-approvals.md` (content in `proposed-content.md`), describing only behaviour stated in the commits. Add a sidebar entry under Guides in `.vitepress/config`. Add a pointer to the portal entry in `docs/platform/components.md`. Unclear points are marked TODO for the commit authors.

## Alternatives
- Fold into `docs/security/authorization.md`: dropped, the audience is approvers rather than policy readers.
- Publish the internal mctl-api orchestrator doc: dropped, too internal.

## Impact
- Sidebar: yes, one new entry under Guides.
- Mermaid: one sequence diagram included.
- Versioning: applies to main; production versions unverified.
