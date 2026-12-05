# Academy A4: unified server-authoritative learning session runtime

## Context

Issue mctlhq/mctl-academy#707 (epic #634, roadmap v1.2 / A4) asks for one
session state machine with `mode` `practice|mock_exam`, a compact tool set,
server-side ownership, versioning, first-answer scoring and idempotency, a
least-privilege scope design, and the conflict contract that A6 (#709) will
consume. Practice ships first; mock policy belongs to A7 (#710). The owner GO of
2026-12-05 limits A4 to research, a proposal that stays `proposed`, and
independent review. It authorizes no implementer, no new or write OAuth scope,
no deploy and no flag change. The epic manifest makes A4 depend on A2 (#705).

This revision follows the owner-approved EpicDefinition split
(mctlhq/.github#459 and the #707 handoff). The A4 milestone is the shared
server-authoritative learning-session domain and the Web adapter, practice
first, including the scope design and the conflict-contract design. Its
execution slices are PR1 and PR2 (`tasks.md`). The MCP session tools, the wiring
of scope step-up and re-consent and the authorization checks on that surface
belong to the later **required** milestone `a4-mcp`, which has no issue bound to
it. That work is pending an issue binding and a separate authorization; its
design and acceptance stay in this proposal so that nothing is lost, and none of
it is an A4 implementation gate. MCP start, submit and finish also stay deferred
there, because the learner-confirmation gate carried from #634 is not met
(`design.md`).

Evidence is pinned to mctl-academy main
`5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d` (release 0.1.125; since
`5dc6c78`, which included #731, only a `PUBLIC_BASE_URL` message in
`mcp-auth.mjs` after line 170, auth fingerprint tests and docs changed, so the
cited lines are the same) and mctl-gitops main
`ff89911ad`, where labs runs `ACADEMY_MCP`, `ACADEMY_MCP_AUTH` and
`ACADEMY_MCP_CIMD` all `on`
(`platform-gitops/services/labs/mctl-academy/values.yaml`).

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
| The 401/403 challenge and PRM advertise every invariant scope | `server/academy/mcp-me.mjs:48-70` |
| Consent update replaces scopes; a non-superset revokes the pair | provider `authorize-BNRNu0Vn.mjs:260-285`; `migrations/1755300000000_oauth-revocation.mjs:141-151` |
| CIMD rows receive provider-level registration scopes, not the document's | provider `authorize-BNRNu0Vn.mjs:5185-5187,5589-5592,5623-5640` |
| Operator-created clients are frozen; a changed spec is `conflict` | `server/academy/oauth-client-policy.mjs:121`; `server/academy/oauth-client-store.mjs:126-133` |
| Lock order user, client, pair advisory, consent | `migrations/1755400000000_oauth-request-fence.mjs:43,79-111` |
| Consent copy and PRIVACY.md state an app cannot read answers or questions | `client/src/content/consentCopy.ts:10`; `PRIVACY.md:61-62` |
| Pools 6 (app) + 4 (auth), role limit 30 | `server/db-pool.mjs:16`; `cluster.yaml:368-372` (mctl-gitops) |
| `/mcp/me` limits: 600/min per client address, 60/min per token; body 8 KiB | `server/academy/mcp-auth.mjs:47-51`; `server/academy/mcp-guards.mjs:7` |
| Question content is all rights reserved; redistribution needs written permission | `content/LICENSE:14-22` |
| On reconnect the client backfills only the latest local attempt per question | `client/src/services/progressStore.ts:490-533` at `ea93e325845f56cf299542dce9e2b0b33bdce7a3` |
| The server inserts an attempt without an idempotency key, so a second POST of one answer is a second insert | `server/db.mjs:126-154` at `ea93e325845f56cf299542dce9e2b0b33bdce7a3` |

The last two rows come from a source review at the later SHA named in them. No
runtime issue was reproduced, and nothing is fixed by this proposal.

## User stories

- AS a signed-in learner I WANT my practice session kept on the server SO THAT I
  can continue it on the web, and later see it in an AI host.
- AS a learner I WANT only answers I chose to count, exactly once, SO THAT
  retries, stale cards or an assistant do not change my progress.
- AS a learner I WANT practice access granted separately, without losing the
  connection I already have.
- AS the maintainer I WANT one domain layer, with mock added later as a policy.

## Acceptance criteria (EARS)

These are the A4 criteria, except the last group, which is `a4-mcp`.

Runtime
- THE SYSTEM SHALL implement one session domain module with a `mode` policy;
  `mock_exam` SHALL be refused with `mode_not_available` until A7.
- THE SYSTEM SHALL select and grade only from the eligible server bundle, never
  `server/questions.mjs`.
- WHILE an active session exists for (learner, course, mode) THE SYSTEM SHALL
  return it from start; replacing it SHALL require its id and expected version.
- IF no pending item is available THEN THE SYSTEM SHALL report the session
  active and blocked, and SHALL end it only on an explicit finish or replace.
- THE SYSTEM SHALL limit each learner to 20 new sessions and 200 new items per
  UTC day for MCP (D7) and count web starts separately (D12).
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

Web adapter
- WHEN the learner submits a session-backed answer on the web THE submit to
  `/api/practice-sessions` SHALL be the only write of that answer: neither the
  local progress log nor the reconnect backfill SHALL also produce a legacy
  `POST /api/attempts` for it. This holds for an accepted, replayed, failed or
  unknown outcome, and after retry, reload, reconnect and sync.
- THE client SHALL NOT put a session-backed answer into the local progress log
  as unsynced at any time. If it records the answer there, it SHALL do so only
  from server feedback, with the server `attemptedAt`, as already synced, one
  row per (questionId, `attemptedAt`).
- THE SYSTEM SHALL keep the legacy flow for guests and the old SPA unchanged:
  `/api/attempts`, the local progress log and the backfill after sign-in.

Authority, authorization, deletion
- THE SYSTEM SHALL take the learner id only from the authenticated identity of
  the adapter, which in A4 is the web session.
- IF a session id is unknown or foreign THEN THE SYSTEM SHALL answer `not_found`
  identically.
- IN A4 THE SYSTEM SHALL register no MCP session tool, read or write, and SHALL
  add no OAuth scope and change no provider configuration, metadata, challenge
  or consent page.
- WHEN the learner clears history on the new release THE SYSTEM SHALL delete
  their sessions in the same transaction; account deletion SHALL cascade. The
  old-image limits stated in `design.md` apply during rollout and rollback.

Performance and compatibility
- Server time for a web answer submit SHALL be p95 <= 200 ms from request to
  response, network excluded, on 200,000 synthetic attempts with 15 concurrent
  learners. Host end-to-end p95 <= 1 s is A5's separate measure.
- THE SYSTEM SHALL add no service, pool, worker, cron or model call.
- WHILE all session flags are off THE SYSTEM SHALL behave as at the pinned SHA
  (tools, metadata, challenge, consent page); only the clear-history transaction
  differs, with the same visible result.
- Migrations SHALL be additive and reversible; `down` leaves `attempts` rows.

Pending in `a4-mcp` (required, unbound; needs an issue binding and a separate
authorization; not A4 acceptance)
- THE SYSTEM SHALL take the learner id on the MCP surface only from the token
  row.
- THE SYSTEM SHALL NOT accept a scored write over MCP; the learner submits on
  Academy's signed-in same-origin web page (D2).
- THE SYSTEM SHALL NOT send the Academy question-bank payload to a host without
  written authorization. A separately approved pilot MAY use a small, explicitly
  licensed set, subject to the existing eligibility and evidence checks (D3).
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
- MCP read tools SHALL be measured for p95 with the bearer check included.

## Out of scope

For A4: every MCP session tool, scope wiring, step-up and re-consent, and MCP
authorization checks (all `a4-mcp`; MCP session writes there stay deferred under
D2 and need A5 evidence); mock timing, weighting, navigation and revision (A7);
the practice MCP App (A5); cross-host proof and moving the web practice screen
to sessions (A6); guest sessions; offline queueing; any production, account,
client-registration or scope action.

## Owner decisions

Owner decisions D1-D13 are recorded and stated in `design.md`. For D1 and D4-D13,
owner `mashkovd` recorded on #707 on 2026-12-05
([comment](https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193)):
"A4: D1, D4-D13 as recommended." A4's PR1 and PR2 need A2 done, an independent
review of this proposal, a check that it matches the recorded choices and a fresh
owner approval bound to its content digest; no later PR review replaces the
proposal review or that approval. D1, D4, D5 and D11, with D2 and D3 as
constraints, govern `a4-mcp`. The recorded decisions authorize no
implementation, no `a4-mcp` work, no scope change and no live action.
