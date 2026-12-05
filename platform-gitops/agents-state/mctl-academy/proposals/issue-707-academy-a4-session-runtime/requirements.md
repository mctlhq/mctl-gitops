# Academy A4: unified server-authoritative learning session runtime

## Context

Issue mctlhq/mctl-academy#707 (epic #634, A4) asks for one session state machine
with `mode` `practice|mock_exam`, a compact tool set, server-side ownership,
versioning, first-answer scoring and idempotency, a least-privilege scope
design, and the conflict contract that A6 (#709) consumes. Practice ships first;
mock policy belongs to A7 (#710).

On 2026-12-05 the epic manifest was split (mctlhq/.github#459, owner approved;
recorded on #707). **This issue, and this proposal, cover the shared session
domain, the web adapter, and the scope and conflict-contract design.** The MCP
session tools, scope step-up and re-consent, and their validation are work item
`a4-mcp`, issue mctlhq/mctl-academy#746 (binding: mctlhq/.github#460, merged
2026-12-05T17:02Z). Closing #707 does not satisfy them. Their design is kept,
labelled, in `design.md`, "Tracked by #746".

The owner decisions of 2026-12-05 are recorded in `design.md`, "Owner
decisions". They approve no implementation: the proposal stays `proposed`, and
no implementer, OAuth scope, deploy or flag change is authorized. The manifest
makes A4 depend on A2 (#705), which was closed on 2026-12-05.

Evidence is pinned to mctl-academy main
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8` (release 0.1.128 and later
documentation commits) and mctl-gitops main `8311036ec`, where labs runs image
`0.1.128` with `ACADEMY_MCP`, `ACADEMY_MCP_AUTH`, `ACADEMY_MCP_CIMD`,
`ACADEMY_MCP_APPS` and `ACADEMY_MCP_DASHBOARD` all `on`
(`platform-gitops/services/labs/mctl-academy/values.yaml`). Since the earlier
pin `5e4d7af` the catalogue view (A1, #730, 0.1.126) and the personal dashboard
(A3, #706, 0.1.127) shipped; neither added a tool, scope, route or migration.

## Evidence matrix (what exists today)

| Fact | Evidence |
| --- | --- |
| Web attempt write: cookie session, same-origin, server grades `optionId`; no idempotency key | `server/routes/attempts.mjs:34-73` |
| `attempts` is append-only in application code; the selected option is not stored | `server/db.mjs:126-133`; `migrations/1754596800000_initial-schema.mjs:50-65` |
| Latest-per-question reads are bounded and index-guarded | `server/db.mjs:171-311,322-370` |
| "Clear history" is one `DELETE FROM attempts` for the learner | `server/db.mjs:382-385`; `server/routes/attempts.mjs:90-98` |
| Account deletion is one `DELETE FROM "user"` with cascades and one conflict retry | `server/routes/account.mjs:43-57` |
| The web grader deliberately accepts withdrawn questions | `server/questions.mjs:31-38,94-102` |
| One eligibility rule builds the web bundle and a hash-manifested server copy with stems, options, flags, explanations and sources | `scripts/lib/content-model.mjs:471,480`; `scripts/build-content-bundle.mjs:66,79-99,173-186`; `Dockerfile:49` |
| The MCP catalog projection exposes no question text | `server/academy/catalog.mjs:17-19,186` |
| Questions have a stable id and option ids `a`-`d`, no content version | `content/schemas/question.schema.json` |
| Web practice: client queue, shuffle, unseen first, first answer scored, skip allowed | `client/src/practice/usePracticeSession.ts:65-82,191-207` |
| Web mock: client clock, `sessionStorage` | `client/src/exam/session.ts:25-35`; `client/src/exam/persistence.ts:4-8` |
| One resource scope beyond `offline_access`; the verifier requires only it | `server/academy/mcp-auth.mjs:38-40`; `server/academy/bearer.mjs:56-75,101-104` |
| The 401/403 challenge and PRM advertise every invariant scope | `server/academy/mcp-me.mjs:51-73` |
| Consent update replaces scopes; a non-superset revokes the pair | provider `authorize-BNRNu0Vn.mjs:260-285`; `migrations/1755300000000_oauth-revocation.mjs:141-151` |
| CIMD rows receive provider-level registration scopes, not the document's | provider `authorize-BNRNu0Vn.mjs:5185-5187,5589-5592,5623-5640` |
| Operator-created clients are frozen; a changed spec is `conflict` | `server/academy/oauth-client-policy.mjs:121`; `server/academy/oauth-client-store.mjs:126-133` |
| Lock order user, client, pair advisory, consent | `migrations/1755400000000_oauth-request-fence.mjs:43,79-111` |
| Consent copy and PRIVACY.md state an app cannot read answers or questions | `client/src/content/consentCopy.ts:10`; `PRIVACY.md:61-62` |
| Pools 6 (app) + 4 (auth), role limit 30 | `server/db-pool.mjs:16`; `cluster.yaml:370-373` (mctl-gitops) |
| `/mcp/me` limits: 600/min per client address, 60/min per token; body 8 KiB | `server/academy/mcp-auth.mjs:47-51`; `server/academy/mcp-guards.mjs:7` |
| Question content is all rights reserved; redistribution needs written permission | `content/LICENSE:14-22` |
| `/mcp/me` registers the two catalogue tools and `academy_get_progress` only; there is no session tool, table or module | `server/academy/mcp-me.mjs` (`mountPersonalMcp`); `server/academy/`; `migrations/` |
| The A3 dashboard is shipped and live: counts only, in-card read calls, domain links `/practice?course=<id>&domain=<domainId>` | `server/academy/dashboard-widget.mjs:19`; `docs/mcp-personal-dashboard.md` |
| The "recommended domain" rule is shared by web and MCP | `shared/progress.mjs` (`recommendDomain`) |

## User stories

- AS a signed-in learner I WANT my practice session kept on the server SO THAT I
  can continue it on the web (the AI-host surface is #746).
- AS a learner I WANT only answers I chose to count, exactly once, SO THAT
  retries, stale cards or an assistant do not change my progress.
- AS the maintainer I WANT one domain layer, with mock added later as a policy.

## Acceptance criteria (EARS)

Runtime
- THE SYSTEM SHALL implement one session domain module with a `mode` policy;
  `mock_exam` SHALL be refused with `mode_not_available` until A7.
- THE SYSTEM SHALL select and grade only from the eligible server bundle, never
  `server/questions.mjs`.
- WHILE an active session exists for (learner, course, mode) THE SYSTEM SHALL
  return it from start; replacing it SHALL require its id and expected version.
- IF no pending item is available THEN THE SYSTEM SHALL report the session
  active and blocked, and SHALL end it only on an explicit finish or replace.
- THE SYSTEM SHALL count new sessions and new items per learner per UTC day per
  channel, with a web ceiling of 40 sessions and 1,000 items (D12); the policy
  SHALL carry the MCP limit of 20 sessions and 200 items (D7), which nothing in
  A4 exercises.
- THE SYSTEM SHALL default a session to 10 items of filter `remaining`, with a
  maximum of 50 (D7), and SHALL accept an optional practice domain (D13).
- IF a stored session has a mode this release does not implement THEN get,
  submit, finish and results SHALL answer `mode_not_available`, disclose nothing
  of it and write nothing; the purge SHALL skip unfinished `mock_exam` rows.

Answers
- WHEN the first answer to an item is accepted THE SYSTEM SHALL insert exactly
  one `attempts` row, update the item and increment `sessionVersion` atomically;
  no existing `attempts` row SHALL be updated. A skip writes no attempt.
- IF the same idempotency key arrives with the same canonical payload, for
  submit, for a creating start or for one of the 20 most recent resumed starts
  of a session, THEN THE SYSTEM SHALL return the recorded result without a
  write; with a different payload, `idempotency_conflict`.
- WHEN an answer is recorded THE feedback SHALL carry the server `attemptedAt`
  of its attempt, serialized as `GET /api/attempts` serializes it.
- IF `expectedSessionVersion` is stale THEN THE SYSTEM SHALL return
  `version_conflict` with the caller's snapshot and write nothing; no layer SHALL
  replay the answer onto another question.
- UNTIL the learner's answer to an item is committed THE SYSTEM SHALL send
  nothing that is a function of its key: no flag, correct option id,
  explanation, excerpt, or revision, hash or version computed over the key.

Content change
- IF an item is gone or its public or keyed revision differs THEN replay and
  results, in active, finished and expired sessions, SHALL return only position,
  question id, the learner's stored selection and outcome where present, and
  `contentChanged`.
- WHEN a session finishes THE SYSTEM SHALL store its score, denominator and
  withdrawn count once.

Authority and deletion
- THE SYSTEM SHALL take the learner id only from the web session in A4; no input
  SHALL name a user.
- IF a session id is unknown or foreign THEN THE SYSTEM SHALL answer `not_found`
  identically.
- IN A4 THE SYSTEM SHALL register no MCP session tool and SHALL change no OAuth
  scope, metadata, challenge or consent page.
- WHEN the learner clears history on the new release THE SYSTEM SHALL delete
  their sessions in the same transaction; account deletion SHALL cascade. The
  old-image limits stated in `design.md` apply during rollout and rollback.

Scope and conflict-contract design
- THE A4 design SHALL name the least-privilege scope each session operation
  needs, SHALL widen no existing scope and SHALL pre-grant no write scope.
- THE A4 design SHALL define one typed conflict contract with an authorized
  snapshot, used by the web adapter and reusable by A6 (#709) and #746.

Privacy disclosure (D9)
- BEFORE `ACADEMY_SESSIONS` is enabled PRIVACY.md SHALL say that practice
  sessions are stored on the server, expire after 30 idle days and are purged 90
  days after finish or expiry, opportunistically at a start, with no guaranteed
  deletion deadline; the published text SHALL be verified before the flag is
  turned on.

Performance and compatibility
- Server time for a web answer submit SHALL be p95 <= 200 ms from request to
  response, network excluded, on 200,000 synthetic attempts with 15 concurrent
  learners. Host end-to-end p95 <= 1 s is A5's separate measure.
- THE SYSTEM SHALL add no service, pool, worker, cron or model call.
- WHILE `ACADEMY_SESSIONS` is off THE SYSTEM SHALL behave as at the pinned SHA;
  only the clear-history transaction differs, with the same visible result.
- Migrations SHALL be additive and reversible; `down` leaves `attempts` rows.

## Tracked by #746, not part of this proposal's implementation

Criteria kept from the earlier revision. They belong to work item `a4-mcp`
(#746), need their own proposal or amendment there, and closing #707 does not
satisfy them. Gates D2 and D3 apply.

- WHEN an MCP adapter exposes the session operations THE SYSTEM SHALL take the
  learner id only from the token row.
- IF a token lacks the practice scope THEN THE SYSTEM SHALL answer 403
  `insufficient_scope` with a challenge listing baseline, already consented and
  required scopes.
- WHEN a step-up widens a consent THE SYSTEM SHALL keep other tokens of that
  client working; no grant SHALL gain a scope without a consent screen.
- WHILE practice scopes are enabled THE SYSTEM SHALL advertise only baseline
  scopes in AS metadata, PRM and the 401 challenge, and an authorize without
  `scope` SHALL yield only the baseline.
- BEFORE any rollback below the scope floor THE operator SHALL revoke grants
  that carry a practice scope.
- THE SYSTEM SHALL validate stable identity, revocation and deletion on the MCP
  surface, and SHALL measure MCP read tools with the bearer check included.
- WHILE D2 holds THE SYSTEM SHALL register no MCP tool that starts, answers or
  finishes a session.
- WHILE D3 holds THE SYSTEM SHALL send no Academy question-bank payload
  (questions, options, explanations, excerpts) to an AI host without written
  permission. The only exception is a separately approved pilot on a small,
  explicitly licensed set whose questions pass the same eligibility and
  evidence checks, with fresh consent for any further learner data.
- THE SYSTEM SHALL enforce that exception server side with an allowlist of the
  exact pilot question ids, and SHALL fail closed: IF the allowlist is absent,
  empty or unreadable, an item is not on it, an item fails the eligibility or
  evidence checks, or a session holds any item outside it, THEN the response
  SHALL carry no bank payload for that item or session.
- IF the pilot would use further learner data THEN THE SYSTEM SHALL obtain fresh
  consent first.

## Out of scope

MCP session tools, scope creation, step-up, re-consent and their validation
(#746); MCP session writes (D2); mock timing, weighting, navigation and revision
(A7); the practice MCP App (A5); moving the web practice screen to sessions (A6);
the host round trip (#747); guest sessions; offline queueing; any production,
account, client-registration or scope action.

## Open decisions

D1-D13 are decided (`design.md`, "Owner decisions"). What is still open is listed
there under "Still open"; none of it blocks the domain or the web adapter.
