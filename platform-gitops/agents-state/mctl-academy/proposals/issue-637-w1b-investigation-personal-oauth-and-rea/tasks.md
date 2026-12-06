# Tasks: issue-637-w1b-investigation-personal-oauth-and-rea

This proposal (issue #637) is the investigation deliverable: the AS verdicts in
design.md (A CONDITIONAL GO, B1 NO-GO, B2 NO-GO as an AS). Approving it
authorizes **only task 1 below**, the preparatory dependency PR that design.md
"W1b-impl" item 1 already calls a separate PR.

Task 1 registers no plugin, adds no route, flag, migration, client, consent
page or token issuance, and makes no GitOps, Portal, ZITADEL or deploy change.
`ACADEMY_MCP` and `ACADEMY_MCP_AUTH` stay unset everywhere. Stop and report on
any sign-in regression or lockfile conflict rather than widening scope.

- [ ] 1. Preparatory PR in mctl-academy: pin `better-auth` exactly at `1.7.29` (currently `^1.7.15`, bun.lock 1.7.15) and add `@better-auth/oauth-provider` exactly at `1.7.29` as a dependency, then update `bun.lock`. Do not import or register the plugin anywhere, and make no other source change unless it is strictly required by the better-auth upgrade itself (each such change justified in the PR body with the upstream release note). — DoD:
  - The full `test:server` list passes unchanged, including `tests/auth.test.mjs`, `tests/zitadel.test.mjs`, `tests/zitadel-signin.test.mjs`, `tests/github-signin.test.mjs` and `tests/account.test.mjs`. `lint`, `typecheck`, `test:content`, the client build and the existing e2e suites pass unchanged.
  - The PR body lists the better-auth release notes between 1.7.15 and 1.7.29 (links), calls out every breaking or security-relevant change for the GitHub, Google and ZITADEL (`genericOAuth`) sign-in paths, and states whether the database schema better-auth expects changed. If it did, stop and report: no migration in this task.
  - Flag-off behaviour is unchanged: `/mcp`, `/mcp/me`, `/.well-known/oauth-protected-resource*`, `/.well-known/oauth-authorization-server*` and `/api/auth/oauth2/*` return the same status as before the change (record before and after).
  - The PR body records the image size before and after, measured against the 512Mi limit.
  - The PR uses `Refs #637` and `Refs #634`, never a closing keyword.

## Deferred — NOT TASKS FOR THIS IMPLEMENTER

The rest of the W1b-impl slice is roadmap only. It needs its own amended
proposal and a separate owner approval after task 1 is merged. Each item keeps
the acceptance criteria in requirements.md and the design in design.md
"W1b-impl" items 2-10:

| Former task | Content |
|---|---|
| 2 | `ACADEMY_MCP_AUTH` flag and boot assertions |
| 3 | OAuth tables migration with explicit `ON DELETE CASCADE` and a down migration |
| 4 | `oauthProvider` configuration (opaque tokens, no DCR/CIMD, PKCE S256, one resource, one scope, TTLs, rotation) |
| 5 | Operator script for pre-registered clients |
| 6 | Consent page |
| 7 | Bearer verifier `server/academy/bearer.mjs` |
| 8 | Personal transport `/mcp/me` and PRM |
| 9 | `getUserAttemptLog` and the `getUserAttempts` tie-break |
| 10 | `academy_get_progress` |
| 11 | "Connected apps" revocation |
| 12 | Docs and PRIVACY.md draft |
| 13 | Test list wiring |

The synthetic proof plan T1-T15 (formerly the Tests section of this file)
applies to those later slices and is preserved in git history at the
investigator commit. Token issuance in any deployed environment remains a
separate owner decision (G1b-issue) after the privacy preconditions in
design.md are merged.

## Rollback

Task 1 is a dependency-only change: revert the mctl-academy PR. No data,
schema, route or configuration changes, so nothing else to undo.
