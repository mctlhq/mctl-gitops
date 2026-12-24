# How DevLoop approvals and the decide page work

version-status: unverified, see commit SHA

## Context
Between 2026-12-08 and 2026-12-10, mctl-api gained several user-visible changes to the DevLoop approval flow: the decide page accepts a link carrying only the content digest (`xd`) (mctl-api:c334d9c), shows a fail-closed eligibility explanation for advisory proposal review in observe mode (mctl-api:909da92), and shows requester and expiry in a readable form (mctl-api:a037696). mctl-portal added an Approve link on the proposal detail page that opens the decide page bound to the shown content digest (mctl-portal:a1967d4; related 1baa483, c35ed02, 24ce7bc, 80cd4e2).

docs.mctl.ai has no page on DevLoop, approvals or the decide page (context/docs-tree.md snapshot 2026-04-27). Users reach these pages today with nothing to explain them. An internal doc exists only in mctl-api (`docs/orchestrator-devloop.md`). Production versions are unverified.

Overlap note: existing proposals `devloop-decide-page-mfa`, `devloop-grant-approval` and `approve-content-digest` may cover adjacent ground. The implementer should reconcile them before merging.

## User stories
- AS a tenant owner I WANT to know what the decide page shows and what a content-digest link does SO THAT I approve exactly the content I reviewed.
- AS a platform admin I WANT to know which checks still apply (sign-in, second factor, admin) SO THAT I can trust links shared with me.
- AS a portal user I WANT to know why Approve may be missing on a proposal SO THAT I can ask an operator to configure it.

## Acceptance criteria (EARS)
- WHEN a reader opens the DevLoop approvals guide THE SYSTEM SHALL explain that a decide link may carry only the content digest (`xd`) and is applied to the DevLoop's newest grant only if that grant approves exactly that content.
- WHEN a reader opens the guide THE SYSTEM SHALL state that sign-in, second factor and admin checks are unchanged by digest links.
- WHEN a reader opens the guide THE SYSTEM SHALL state that the decide page shows a fail-closed eligibility explanation for advisory proposal review in observe mode, and that existing approve/reject paths are unchanged.
- WHEN a reader opens the guide THE SYSTEM SHALL state that the portal Approve button only opens the decide page bound to the shown digest and approves nothing itself.
- IF `mctl.proposals.decideBaseUrl` is not set THEN THE SYSTEM SHALL document that the portal shows no approval link.
- WHILE observe mode is described THE SYSTEM SHALL mark it as advisory and carry `<TODO: confirm with author of 909da92>` for exact semantics.
- THE SYSTEM SHALL carry the note "version-status: unverified, see commit SHA".

## Out of scope
- Internals of the orchestrator DevLoop (stay in mctl-api docs).
- Screenshots, video, localisation.
- Migration guidance for older link formats.
