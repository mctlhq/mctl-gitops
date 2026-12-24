# Fix stale links and copy after mctl.ai Platform/Approach retirement

version-status: mctl-web 7.35.2 confirmed in prod via mctl-gitops bump 8049837 (2026-12-18); individual commit SHAs below are cited from the inbox.

## Context
Between 2026-12-14 and 2026-12-18, mctl-web retired the human-facing Platform and Approach pages on mctl.ai (legacy anchors/redirects kept) and dropped the platform offer (4426386, b5e9955, 567af9f, c585f7f). Related changes: the Job Feed host is jf.mctl.ai, not jb.mctl.ai (b1b3e37), and setup links, Contact and the privacy policy were simplified (d227d56).

Docs pages that describe or link to those pages (docs/platform/overview.md, docs/getting-started/index.md, docs/reference/faq.md) may be stale. The page bodies were not available to the spec-writer, so this proposal is an audit checklist plus a patch template.

## User stories
- AS a reader I WANT docs links to mctl.ai to land on live pages SO THAT I do not hit retired pages.
- AS a reader of the Job Feed link I WANT the correct host SO THAT the link works.
- AS a docs maintainer I WANT a precise list of links to check SO THAT the fix is mechanical.

## Acceptance criteria (EARS)
- WHEN a reader follows any docs link to mctl.ai/platform or mctl.ai/approach THE SYSTEM SHALL land on a live page or a documented redirect, or the link SHALL be replaced.
- WHEN a reader opens docs/platform/overview.md THE SYSTEM SHALL contain no description of a platform offer that was dropped.
- IF any docs page references `jb.mctl.ai` THEN THE SYSTEM SHALL use `jf.mctl.ai`.
- WHEN a docs page links to Contact, setup or privacy pages on mctl.ai THE SYSTEM SHALL point to current URLs `<TODO: confirm with author of d227d56>`.
- IF docs describe invited-user sign-in via the Platform page THEN THE SYSTEM SHALL be reconciled with 29b1753 / 6ad5f3f (OIDC) or the passage removed.

## Out of scope
- Rewriting the Platform overview beyond removing stale claims.
- Documenting the new mctl.ai pages in depth.
- Redirect configuration on mctl.ai.
