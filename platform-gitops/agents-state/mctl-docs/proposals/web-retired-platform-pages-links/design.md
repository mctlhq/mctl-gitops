# Design: web-retired-platform-pages-links

version-status: mctl-web 7.35.2 in prod (gitops 8049837)

## Source commits
- mctl-web:4426386, b5e9955, 567af9f, c585f7f — retire human Platform and Approach pages; clarify app setup; restore developer pages; drop the platform offer
- mctl-web:b1b3e37 — fix: Job Feed host is jf.mctl.ai, not jb.mctl.ai
- mctl-web:d227d56 — feat(web): simplify setup links, Contact and the privacy policy
- (check only) mctl-web:29b1753, 6ad5f3f — invited platform sign-in through OIDC

## Current state of documentation
- docs/platform/overview.md, docs/getting-started/index.md, docs/reference/faq.md: suspected stale links/copy; bodies not verified.

## Proposed solution
Run a link audit (see proposed-content.md for commands), then edit each hit: replace retired mctl.ai/platform and /approach links with docs-internal pages or mctl.ai root, fix `jb.mctl.ai` to `jf.mctl.ai`, and delete claims about the dropped offer. No sidebar change.

## Alternatives
- Rely on mctl-web redirects: dropped, they are legacy-anchor only and may change.
- Single "mctl.ai site map" docs page: dropped, adds maintenance.

## Impact
- No sidebar/nav change; no mermaid.
- Applies to the main docs branch.
