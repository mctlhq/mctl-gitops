# Academy publication readiness: OpenAI Plugin Directory submission package (research)

## Context

Issue mctlhq/mctl-academy#824 (owner GO_RESEARCH 2026-12-08, parent #634) asks
for an evidence-backed readiness assessment and a reviewable, not-yet-submitted
package so that MCTL Academy can be listed in the universal ChatGPT/Codex Plugin
Directory. The run is research only. It does not implement anything, change
production configuration, register an OAuth client, test with real learner
accounts, upload, submit, publish or merge. Readiness and authorization to
submit are deliberately separate: this proposal can conclude "ready with
amendments" for a candidate, and submitting still needs its own explicit owner
decision.

Three candidates are compared: (A) the anonymous catalogue endpoint
`https://academy.mctl.ai/mcp`, (B) the personal read-only endpoint
`https://academy.mctl.ai/mcp/me` (catalogue plus `academy_get_progress` behind
OAuth/CIMD), and (C) interactive practice, which is gated on the open issue
#708. The proposal is grounded in main HEAD
`c996e18c25d870482c0dbe506c2fa7232d730f27` (package.json 0.1.145). It also
uses the deployed release, which is image `0.1.144` with digest
`sha256:2a181889...702841b` in `labs/mctl-academy` per gitops values and
`mctl_get_service_status`. Anonymous, read-only probes of the live
endpoints were also used. The official OpenAI pages were retrieved on
2026-12-07.

## User stories

- AS the Academy owner I WANT a single readiness matrix (PASS / FAIL / NOT_RUN / NA) against the current OpenAI submission rules, with citations and code paths, SO THAT I can decide whether, and with which candidate, to submit.
- AS the Academy owner I WANT a complete draft package (file tree, `plugin.json`, `mcp.json`, Codex overlay, listing copy, test cases, annotation justifications, asset list) SO THAT a later, separately approved task can assemble and upload it without re-research.
- AS the Academy owner I WANT a list of the manual dashboard and identity steps only I can perform, with unknowns marked, SO THAT nothing is assumed about dashboard access.
- AS a reviewer of this proposal I WANT production evidence kept distinct from repository tests SO THAT a passing unit test is never read as a verified live behaviour.
- AS a learner who finds Academy in the directory I WANT the listed tools to behave exactly as described, read-only, with no personal data in anonymous results, SO THAT installing it carries no hidden side effects.

## Acceptance criteria (EARS)

- WHEN the proposal is reviewed THE SYSTEM SHALL provide a readiness matrix in design.md where every row carries a status of PASS, FAIL, NOT_RUN or NA, an OpenAI source URL with its retrieval date (2026-12-07), and either a repository path at commit `c996e18c` or a production observation. Production observations are labelled separately from repository tests.
- WHEN a requirement could not be executed (for example schema validation of the ZIP, the dashboard tool scan, or Codex behaviour on `/mcp/me`) THE SYSTEM SHALL mark it NOT_RUN and never PASS.
- THE SYSTEM SHALL provide a draft package tree and copyable `plugin.json`, `mcp.json` and `.codex-plugin/plugin.json` for the recommended candidate. Every field shall be traceable to the current OpenAI field rules, and no metadata, URL, credential, challenge token or secret shall be fabricated. Values only the owner can supply shall be explicit `OWNER_INPUT` placeholders, listed in the manual-steps section.
- THE SYSTEM SHALL inventory every tool advertised in production on `/mcp` (from `tools/list` and `resources/list`) and every tool registered for `/mcp/me` in code. For each it shall record the name, title, input schema, annotations, UI resource URI, CSP and `securitySchemes` presence. It shall give an annotation justification that matches the server-provided values.
- THE SYSTEM SHALL document the OAuth posture of `/mcp/me` as served in production. This covers RFC 9728 resource metadata, RFC 8414 server metadata, CIMD support, DCR status, PKCE S256, RFC 9207 `iss`, RFC 8707 `resource` enforcement, scopes, consent, revocation and account deletion. It shall compare all of this with the OpenAI auth page, without registering a client or signing in.
- THE SYSTEM SHALL identify the canonical brand assets by path and SHA-256 digest and confirm that the deployed copies match by digest. It shall use no web-searched, legacy or invented icon, and shall give a screenshot plan based on the real UI with no fabricated screenshots.
- THE SYSTEM SHALL give a recommendation of GO, GO_WITH_AMENDMENTS or HOLD for each of candidates A, B and C, with prioritized blockers, owners, and minimal follow-up work items linked to existing issues (#634, #714, #683, #705-#708, #817, mctlhq/.github#427), without creating duplicate issues.
- IF a follow-up requires code, configuration, OAuth or identity changes THEN THE SYSTEM SHALL list it as a follow-up requiring separate owner approval and shall not implement it in this work item.
- WHILE this work item is open THE SYSTEM SHALL NOT upload, submit, publish, verify a domain, create an OAuth client or grant, change production values, or use real learner accounts.
- IF a listing text would contain a certification vendor's mark THEN THE SYSTEM SHALL keep it out of the display name, short description, starter prompts and test prompts, consistent with `LEGAL.md`, and shall state the independence disclaimer, including non-endorsement by OpenAI.

## Out of scope

- Any source change in mctl-academy (terms page, challenge route, `securitySchemes`, rate-limit changes, endpoint redesign, a merged anonymous+personal endpoint).
- Any production change: gitops values, flags, secrets, OAuth clients (`oauthOps` jobs stay `"false"`), ZITADEL or Google sign-in enablement.
- Creating new GitHub issues. Follow-ups are listed as drafts, and filing them needs owner approval.
- Upload, tool scan, domain verification, identity verification, submission, publication.
- Distribution and product-metrics work owned by #714 (HOLD), interactive practice (#708) and the web MCP Apps host (#817).
- Commercialization (mctlhq/.github#427). Guideline §5.1 forbids selling digital goods inside a plugin anyway.

## Open questions

- Publisher identity: individual or business MCTL verification, which OpenAI organization and project, and whether anyone has the Apps Management Write role. Dashboard access was not observed, so this is unknown.
- Terms of service: no `/terms` page exists (production returns 404), yet `termsOfServiceURL` is required. The owner must decide on the text and its owner. Legal review is outside agent scope.
- Reviewer account for candidate B: production sign-in offers GitHub only (`/api/sign-in-options` returned `zitadel: null`, and Google is not wired in the gitops `externalSecret`). OpenAI requires a reviewer account with no MFA and no email or SMS codes. The question is whether a dedicated non-MFA path is acceptable, for example a ZITADEL reviewer user, which would be a production change.
- Agent Plugins packaging: the submission-errors page lists `plugin_runtime_surface_missing` ("No valid skill or approved local MCP server") and `archive_plugin_files_missing`, while the submission page describes remote-MCP plugins. It is unclear whether a remote-MCP-only package without a skill is accepted. The draft includes one minimal, optional skill, and the question can only be resolved by an upload validation (NOT_RUN).
- `description` length: the submission page says a maximum of 4000 characters (Codex), while the errors page says 1,024 for `plugin_description_too_long`. The draft keeps it under 1,024.
- Brand mark licensing: the repository is Apache-2.0 for code, but no file states the licence or ownership of the hex "A" mark. `client/public/favicon.svg` references `brand/hex.svg`, which is not in this repository. The owner should confirm that the mark is MCTL-owned and say whether #817 or a rebrand will replace it.
- Demo recording: `review.demo_recording_url` is required. It is owner-produced and has not been recorded.
- Codex on `/mcp/me`: there is no recorded live run, and whether Codex uses CIMD and which client document it uses was not observed.
- Country allowlist and translations: the owner chooses. The draft omits `countries`, which keeps the default targeting.
