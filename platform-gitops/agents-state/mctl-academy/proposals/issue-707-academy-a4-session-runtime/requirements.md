# Academy A4: unified server-authoritative learning session runtime

## Context

Issue mctlhq/mctl-academy#707 (epic #634, roadmap v1.2 / A4) asks for one
session state machine with `mode` `practice|mock_exam`, a compact tool set,
server-side ownership, versioning, first-answer scoring and idempotency, a
least-privilege scope design, and the conflict contract that A6 (#709) will
consume. Practice ships first. Mock policy belongs to A7 (#710). The owner GO of
2026-12-05 limits A4 to research, a proposal that stays `proposed`, and
independent review. It authorizes no implementer, no new or write OAuth scope,
no deploy and no flag change. The epic manifest makes A4 depend on A2 (#705).

Evidence is pinned to mctl-academy main
`b52500b15219a04affd188068d96b7eefc46e7fb` (release 0.1.124) and mctl-gitops
main `ff89911ad`, where labs runs `ACADEMY_MCP`, `ACADEMY_MCP_AUTH` and
`ACADEMY_MCP_CIMD` all `on`
(`platform-gitops/services/labs/mctl-academy/values.yaml`).

## Evidence matrix (what exists today)

| Fact | Evidence |
| --- | --- |
| Web attempt write: cookie session, same-origin, server grades `optionId`; no idempotency key | `server/routes/attempts.mjs:34-73` |
| `attempts` is append-only in application code; the selected option is not stored | `server/db.mjs:126-133`; `migrations/1754596800000_initial-schema.mjs:50-65` |
| Latest-per-question read, bounded by question scope, index-backed | `server/db.mjs:259-306`; `migrations/1755500000000_attempts-user-question-latest-index.mjs:95-97` |
| "Clear history" is one `DELETE FROM attempts` for the learner | `server/db.mjs:319-322`; `server/routes/attempts.mjs:90-98` |
| Account deletion is one `DELETE FROM "user"` with cascades and one conflict retry | `server/routes/account.mjs:43-57` |
| `user.id` is better-auth text | `migrations/1754607600000_better-auth-schema.mjs:36-47` |
| The web grader deliberately accepts withdrawn questions | `server/questions.mjs:31-38,94-102` |
| One eligibility rule builds the web bundle and a hash-manifested server copy with stems, options, flags, explanations and sources | `scripts/lib/content-model.mjs:471,480`; `scripts/build-content-bundle.mjs:66,79-99,173-186`; `Dockerfile:49` |
| The MCP catalog projection exposes no question text | `server/academy/catalog.mjs:17-19,186` |
| Questions have a stable id and option ids `a`-`d`, but no content version field | `content/schemas/question.schema.json` |
| Web practice: client queue, shuffle, unseen first, first answer scored, skip allowed, local cursor | `client/src/practice/usePracticeSession.ts:65-82,191-207` |
| Web mock: client clock, `sessionStorage` | `client/src/exam/session.ts:25-35`; `client/src/exam/persistence.ts:4-8` |
| Web sync appends newer server rows and backfills unsynced local rows | `client/src/services/progressStore.ts:453,567` |
| One resource scope beyond `offline_access`; the verifier requires only it | `server/academy/mcp-auth.mjs:38-40`; `server/academy/bearer.mjs:56-75,101-104` |
| The challenge and PRM advertise every invariant scope | `server/academy/mcp-me.mjs:48-70` |
| Operator-created clients are frozen to the invariant scopes; a changed spec is `conflict` | `server/academy/oauth-client-policy.mjs:121`; `server/academy/oauth-client-store.mjs:126-133` |
| A database function that locks user, client and consent and refuses an uncovered scope | `migrations/1755300000000_oauth-revocation.mjs:55-66` |
| Consent copy and PRIVACY.md state that an app cannot read answers or questions | `client/src/content/consentCopy.ts:10`; `PRIVACY.md:61-62` |
| Pools 6 (app) + 4 (auth), role limit 30 | `server/db-pool.mjs:16`; `cluster.yaml:368-372` (mctl-gitops) |
| `/mcp/me` limits: 600/min per client address, 60/min per access token; body 8 KiB | `server/academy/mcp-auth.mjs:47-51`; `server/academy/mcp-guards.mjs:7` |
| Question content is all rights reserved; redistribution needs written permission | `content/LICENSE:14-22` |

## User stories

- AS a signed-in learner I WANT my practice session kept on the server SO THAT I
  can continue it on the web or in an AI host at the exact same question.
- AS a learner I WANT only answers I chose to count, exactly once, SO THAT my
  progress is not changed by retries, stale cards or an assistant.
- AS a learner I WANT to grant practice access separately from progress reading
  SO THAT an app already connected gains nothing without my new consent.
- AS the maintainer I WANT one domain layer for web and MCP, and mock added later
  as a policy, SO THAT there is no second engine or tool family.

## Acceptance criteria (EARS)

Runtime and state
- THE SYSTEM SHALL implement one session domain module with a `mode` policy;
  only `practice` SHALL be accepted, and `mock_exam` SHALL be refused with
  `mode_not_available` until A7.
- THE SYSTEM SHALL select items only from the eligible server bundle, and SHALL
  never use `server/questions.mjs` for session selection or grading.
- WHEN a session starts THE SYSTEM SHALL freeze item order, option display order
  and each item's content revision.
- WHILE an active session exists for (learner, course, mode) THE SYSTEM SHALL
  return it from start instead of creating a second one, unless the caller asks
  to replace it.

Answers
- WHEN the first answer to an item is accepted THE SYSTEM SHALL insert exactly
  one `attempts` row, update the item and increment `sessionVersion` in one
  transaction; no existing `attempts` row SHALL be updated.
- WHEN an item is skipped THE SYSTEM SHALL write no attempt and reveal nothing.
- IF the same idempotency key arrives with the same payload THEN THE SYSTEM SHALL
  return the original feedback without a write, checked before the version.
- IF the same key arrives with a different payload THEN THE SYSTEM SHALL return
  `idempotency_conflict`.
- IF `expectedSessionVersion` is stale THEN THE SYSTEM SHALL return
  `version_conflict` with the caller's current snapshot and write nothing; no
  layer SHALL replay the answer onto another question.
- UNTIL the learner's answer to an item is committed THE SYSTEM SHALL send no
  correctness flag, correct option id, explanation or source excerpt for it, in
  text, `structuredContent`, `_meta` or errors.

Content change
- IF the current item is absent from the serving pod's eligible bundle or its
  revision differs THEN THE SYSTEM SHALL not accept an answer for it, SHALL not
  serve its text, and SHALL offer the next eligible item, without a destructive
  write on a read.
- WHEN a session is finished THE SYSTEM SHALL count unanswered unavailable items
  as `withdrawn`, outside the score denominator.

Ownership, authorization, deletion
- THE SYSTEM SHALL take the learner id only from the verified token row or the
  web session; no tool or route input SHALL name a user.
- IF a session id is unknown or belongs to another learner THEN THE SYSTEM SHALL
  answer `not_found` identically.
- IF a token lacks the practice scope a tool needs THEN THE SYSTEM SHALL answer
  403 `insufficient_scope` and write nothing; no existing grant SHALL gain a
  scope without a new consent screen.
- WHEN consent is revoked THE SYSTEM SHALL refuse the next call, and a write in
  flight SHALL either commit before the revocation or be refused.
- WHEN the learner clears history THE SYSTEM SHALL delete all their sessions in
  the same operation; a delayed retry SHALL recreate no attempt.
- WHEN the account is deleted THE SYSTEM SHALL cascade to sessions and items.
- IF a host offers no server-checkable proof under the owner's decision D2 THEN
  THE SYSTEM SHALL not accept scored answers from it.

Performance and compatibility
- Server time for `academy_submit_answer` SHALL be p95 <= 200 ms, measured from
  request receipt to response, bearer check included, network excluded, on a
  synthetic database of 200,000 attempts with 15 concurrent learners. Host
  end-to-end p95 <= 1 s is measured separately by A5.
- THE SYSTEM SHALL add no service, pool, worker, cron or model call.
- WHILE the session flags are off THE SYSTEM SHALL behave as at the pinned SHA,
  including the tool list, metadata, challenge and consent page.
- Migrations SHALL be additive and reversible; `down` SHALL leave `attempts`
  rows untouched.

## Out of scope

Mock timing, weighting, navigation and answer revision (A7); the practice MCP App
(A5); cross-host proof and moving the web practice screen to server sessions
(A6); guest sessions; offline queueing of session answers; any production,
account, client-registration or scope action.

## Open decisions

The numbered owner decisions D1-D10, each with a recommendation, are in
`design.md`. D1-D4 block implementation of any MCP-facing part.
