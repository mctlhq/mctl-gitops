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

[AM-11] The pin is kept. Between it and mctl-academy main
`f623f6d0672b09d53578dcf7b6d76a2cecf57cf1` (release 0.1.129) no file under
`server/`, `shared/`, `migrations/` or `tests/` changed. By mctl-academy main
`a062e5b9dbeac7d0ccd64824d860b2220daab079` (2026-12-06) that no longer holds.
Release 0.1.130, which labs runs since mctl-gitops `f17aa9b30`, serves
PRIVACY.md as the site's `/privacy` page (mctl-academy#753), adds `/llms.txt`
and `/support`, and installs the image's dependencies from the lockfile;
mctl-academy#754 adds a study plan function to `shared/progress.mjs` and keeps
the order of the recommended domain. No file under `migrations/`,
`server/routes/`, `server/academy/` or `server/middleware/`, nor
`server/db.mjs`, the web practice code or PRIVACY.md changed. Of the facts
cited below, what this changes is how PRIVACY.md reaches the site (the [AM-7]
row).

[AM-10] This text was amended on 2026-12-05 for gate 0.1 of `tasks.md`. Each
change carries a tag `[AM-n]` where it occurs; `tasks.md` lists the tags with
the reason for each. D1-D13 are unchanged. It was revised the same day after
re-review round 1, after the review of its published head and after a review of
that revision, and on 2026-12-06 after the reviews of the head published then,
after a review of the revision that answered them and after the reviews of the
head published next, all recorded under gate 0.1.

## Evidence matrix (what exists today)

| Fact | Evidence |
| --- | --- |
| Web attempt write: cookie session, same-origin, server grades `optionId`; no idempotency key | `server/routes/attempts.mjs:34-73` |
| `attempts` is append-only in application code; the selected option is not stored | `server/db.mjs:126-133`; `migrations/1754596800000_initial-schema.mjs:50-65` |
| Latest-per-question reads are bounded and index-guarded | `server/db.mjs:171-311,322-370` |
| "Clear history" is one `DELETE FROM attempts` for the learner | `server/db.mjs:382-385`; `server/routes/attempts.mjs:90-98` |
| Account deletion is one `DELETE FROM "user"` with cascades and one conflict retry | `server/routes/account.mjs:26-46` ([AM-11]: was `:43-57`; the file has 50 lines) |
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
| [AM-6] The default rate limiter allows 10 requests per 10 minutes per client address | `server/middleware/rate-limit.mjs:34-35` |
| [AM-7] [AM-11] A merge publishes PRIVACY.md in the repository, and at the pin the site footer links to that file. From release 0.1.130 the footer opens the site's own `/privacy`, rendered from a committed module generated from PRIVACY.md that a test holds equal to the file, and the site shows the previous policy until a release ships | at the pin: `client/src/components/AppFooter.vue:10`; at mctl-academy `a062e5b`: `client/src/components/AppFooter.vue:13`, `scripts/build-privacy-page.mjs:40-41`, `tests/privacy-page.test.mjs:69-70`, `CONTRIBUTING.md:71-75` |
| [AM-9] The error log keeps method, path, status and a code-shaped `code` or `error` field, never the query string | `server/middleware/request-log.mjs:8-13,50-67` |
| [AM-9] A missing or corrupt generated artefact is fatal at boot while `ACADEMY_MCP` is `on`; nothing is loaded while it is off | `server/app.mjs:116-122,157-159` |
| [AM-9] Advisory lock classes in use: 1755400000 (OAuth pair lock), 1755500000 (ledger sweep lease) | `migrations/1755400000000_oauth-request-fence.mjs:85-87`; `server/academy/oauth-ledger-sweep.mjs:23` |
| [AM-9] The web practice queue selects by the learner's latest attempt: `remaining` none or incorrect, `mistakes` incorrect, `all` every question; questions never attempted come first | `client/src/practice/usePracticeSession.ts:57-75` |
| [AM-9] The shared database defaults to a 60 s statement timeout and a 10 s lock timeout; a pool connection is waited for at most 5 s | `platform-gitops/infra-components/data/cnpg/shared/cluster.yaml:113-114` (mctl-gitops); `server/db-pool.mjs:16` |
| [AM-9] The limiter answers 429 `{"error":"Too many requests. Please try again later."}`, the same-origin check 403 `{"error":"Cross-origin request rejected."}`, a missing web session is 401, and an unhandled error 500 `{"error":"Internal server error"}` | `server/middleware/rate-limit.mjs:178,205`; `server/middleware/csrf.mjs:23`; `server/routes/attempts.mjs:37`; `server/app.mjs:79-89` |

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
- [AM-3] WHEN a start of a mode this release implements, with a key that has no
  receipt ([AM-9]), comes to read the learner's active session for that course
  and mode and finds it past its `expires_at` THE SYSTEM SHALL first store it
  as finished with reason `expired` and its score, and SHALL then treat the
  start as if no active session existed, both in one transaction; it SHALL NOT
  return the expired session as the active one. IF that start is then refused by
  a later check, one of a `replace`, of the course or domain, of a daily cap or
  of the selection, THEN the stored expiry SHALL remain and no session SHALL be
  created. [AM-9] A row that is already purgeable may then be removed by a purge.
  IF the transaction of the start aborts instead (`temporarily_unavailable`)
  THEN nothing of it SHALL be stored, the expiry included (`design.md`,
  "Implementation clarifications", line 13).
- [AM-13] WHEN a start judges or returns a stored session THE SYSTEM SHALL lock
  its row before it reads its status, expiry or version, so that no purge
  removes it in between; IF the row is gone by then THEN the start SHALL
  proceed as if it did not exist, and a `replace` that names it SHALL answer
  `not_found`.
- [AM-9] WHEN a start passes the input validation of its shape THE SYSTEM SHALL
  run the purge of D9, also when it refuses the start or answers it from its
  receipt as a replay; the purge SHALL NOT fail the start or change its answer.
  That validation judges shape only, so a refusal for its mode, its size or an
  unknown course or domain does not keep a start from purging; a request refused
  for a rate limit, its origin, its web session, the size of its body or its
  shape is no start. The purge SHALL run after the start's own transaction, in
  one of its own under a statement timeout of 2 s and a lock timeout of 1 s,
  SHALL remove at most 20 sessions and 500 quota rows at a time, and SHALL have
  ended before the start is answered. The purge of a replayed start SHALL write
  nothing to the session that the start replayed. Where this document says that
  a request writes nothing, it does not speak of the purge that a start runs.
- [AM-13] THE purge SHALL lock no session before it holds the lock on the user
  row of the session's owner, SHALL pass over the sessions of a learner whose
  user row is held for deletion, and SHALL NOT deadlock with an account deletion
  in whatever order the cascades from the user row run. Stale quota rows are not
  tied to that row (`design.md`, "Implementation clarifications", line 6).
- [AM-9] IF items are pending but none is available THEN THE SYSTEM SHALL
  report the session active and blocked, and, apart from expiry, SHALL end it
  only on an explicit finish or replace.
- THE SYSTEM SHALL count new sessions and new items per learner per UTC day per
  channel, with a web ceiling of 40 sessions and 1,000 items (D12); the policy
  SHALL carry the MCP limit of 20 sessions and 200 items (D7), which nothing in
  A4 exercises.
- THE SYSTEM SHALL default a session to 10 items of filter `remaining`, with a
  maximum of 50 (D7), and SHALL accept an optional practice domain (D13).
- [AM-9] WHEN a session is created THE SYSTEM SHALL select, among the eligible
  questions of the course and the optional domain, for filter `all` every
  question, for `remaining` those with no attempt of the learner or an incorrect
  latest one, and for `mistakes` those whose latest attempt is incorrect; it
  SHALL put questions with no attempt first and shuffle each group, and IF
  nothing is selected THEN it SHALL answer `no_eligible_questions`
  (`design.md`, "Open for the owner", item 11: the recommended option, pending
  the owner's approval of the digest).
- [AM-9] THE SYSTEM SHALL judge a start in the order of `design.md`,
  "Implementation clarifications", line 19; the first check that fails decides
  the answer. Of the starts that have passed the checks before the receipt of
  their key (shape, mode, learner lock, user row), it SHALL refuse with
  `invalid_input` one under a key with no receipt whose size is below 1 or above
  50, and one that would create a session for a course or a domain that the
  bank's course catalogue does not list. A key that has a receipt, sent by such
  a start with a size out of bounds, is a different payload and answers
  `idempotency_conflict`; the same key and size sent with `mode` `mock_exam`
  answer `mode_not_available`. The daily session cap SHALL be judged before the
  selection and the daily item cap after it.
- [AM-9] IF a get by course of a mode this release implements finds no stored
  active session THEN THE SYSTEM SHALL answer `not_found`. WHEN a get or results
  meets a stored active session of such a mode past its `expires_at` THE SYSTEM
  SHALL report it finished as expired, with no current item and no score, and
  write nothing; the snapshot of a replayed submit or start SHALL report such a
  session the same way. A get by course whose `mode` is neither `practice` nor
  `mock_exam` SHALL answer `invalid_input`. For a session of an implemented mode
  stored finished, results SHALL report the stored score, denominator, withdrawn
  count and finish time and SHALL recompute none of them. Each snapshot, and each
  page of results with its summary, SHALL show one committed state (`design.md`,
  "Implementation clarifications", lines 20 and 21).
- IF a stored session has a mode this release does not implement THEN get,
  submit, finish and results SHALL answer `mode_not_available`, disclose nothing
  of it and write nothing; the purge SHALL skip unfinished `mock_exam` rows.
  [AM-5] A get by course without `mode` is a practice lookup and SHALL neither
  select nor disclose such a row. [AM-9] A `replace` that names such a row
  SHALL be refused with the same code, SHALL leave that row unchanged and SHALL
  replace no session; an expiry that the same start stored under [AM-3] for an
  expired session of its own mode remains. A start that itself asks for such a
  mode SHALL be refused with the same code, SHALL disclose nothing of a stored
  session and SHALL write nothing, an expiry included, also under a key that
  has a receipt.

Answers
- WHEN the first answer to an item is accepted THE SYSTEM SHALL insert exactly
  one `attempts` row, update the item and increment `sessionVersion` atomically;
  no existing `attempts` row SHALL be updated. A skip writes no attempt.
- [AM-9] An accepted answer or skip, a finish, a replace (on the session it
  ends) and a stored expiry SHALL each raise `sessionVersion` by one, and
  nothing else SHALL (`design.md`, "Open for the owner", item 10: the
  recommended option, pending the owner's approval of the digest).
- IF the same idempotency key arrives with the same canonical payload, for
  submit within one session ([AM-9]), for a creating start or for one of the 20
  most recent resumed starts of a session, THEN THE SYSTEM SHALL return the
  recorded result without a write; with a different payload,
  `idempotency_conflict`. [AM-1] "Most recent" is by the receipt's
  `created_at`, ties broken by `start_key`. [AM-9] A submit key is looked up in
  the session that the submit names, so the same key sent for another session is
  a new submit (`design.md`, "Open for the owner", item 12: the recommended
  option, pending the owner's approval of the digest). Both outcomes are for a
  request that passes the checks that come before its key is looked up
  (`design.md`, "Implementation clarifications", lines 3 and 19): a start that
  asks for `mock_exam`, and a submit to a stored session of that mode, answer
  `mode_not_available` whatever their key.
- WHEN an answer is recorded THE feedback SHALL carry the server `attemptedAt`
  of its attempt, serialized as `GET /api/attempts` serializes it. [AM-9] A skip
  has no attempt: its feedback, first and replayed, and its item of results
  SHALL carry position, question id and `status` `skipped`, no `attemptedAt`,
  and `contentChanged` once the item has changed. A skip without `optionId` and
  one with `optionId` null are the same payload; a skip with any other
  `optionId` SHALL be `invalid_input`.
- IF `expectedSessionVersion` is stale THEN THE SYSTEM SHALL return
  `version_conflict` with the caller's snapshot and write nothing; no layer SHALL
  replay the answer onto another question. [AM-9] The checks that come before
  the version in `design.md`, "Implementation clarifications", lines 3, 5 and
  12, answer first. Among them: a replayed submit is answered by the idempotency
  rule above, and a submit or a finish that meets a finished or expired session
  of an implemented mode
  answers `session_finished` with the snapshot, stale version or not, and so
  does a start whose `replace` reaches such a session (`design.md`,
  "Implementation clarifications", line 12). For an expired one, storing the
  expiry and its score is all that the refused request writes to it.
- UNTIL the learner's answer to an item is committed THE SYSTEM SHALL send
  nothing that is a function of its key: no flag, correct option id,
  explanation, excerpt, or revision, hash or version computed over the key.
  [AM-9] The "Content change" report below, and what follows from it, does
  depend on whether the stored and the serving key are equal. THE SYSTEM SHALL
  report a pending or skipped item whose key alone differs exactly as it
  reports any other change of that item, and the report SHALL NOT differ with
  which option is or was correct. This exception is the recommended option of
  `design.md`, "Open for the owner", item 7, pending the owner's approval of
  the digest.

Content change
- IF an item is gone or its public or keyed revision differs THEN replay and
  results, in active, finished and expired sessions, SHALL return only position,
  question id, the learner's stored selection and outcome where present, and
  `contentChanged`. [AM-9] "Outcome" is `correct` with the `attemptedAt` of its
  attempt for an answered item and `status` for any other, as the "Changed or
  gone" column of `design.md`, "Content change", lists them.
- WHEN a session finishes THE SYSTEM SHALL store its score, denominator and
  withdrawn count once, [AM-12] and with them the time it finished. The database
  SHALL accept no finished session that lacks one of the four, and no unfinished
  session that holds one of them. [AM-9] An expiry finishes the session, for
  this criterion, with the write that stores it, however long after `expires_at`
  that comes: the time SHALL be that of the write, and the score, denominator and
  withdrawn count those that the bundle serving it gives (`design.md`, "Open for
  the owner", item 13: the recommended option, pending the owner's approval of
  the digest).

Authority and deletion
- THE SYSTEM SHALL take the learner id only from the web session in A4; no input
  SHALL name a user.
- IF a session id is unknown or foreign THEN THE SYSTEM SHALL answer `not_found`
  identically.
- [AM-9] IF a start, submit or finish finds the learner's account already gone
  THEN THE SYSTEM SHALL answer `not_found` and write nothing.
- IN A4 THE SYSTEM SHALL register no MCP session tool and SHALL change no OAuth
  scope, metadata, challenge or consent page.
- WHEN the learner clears history on the new release THE SYSTEM SHALL delete
  their sessions in the same transaction; account deletion SHALL cascade. The
  old-image limits stated in `design.md` apply during rollout and rollback.
- [AM-4] THE clear-history transaction SHALL take the learner lock and then the
  lock on the learner's user row before it deletes, so that a clear and an
  account deletion of the same learner cannot deadlock; IF the account is
  already gone THEN the clear SHALL delete nothing. [AM-13] It SHALL delete the
  sessions before the attempts, so that it cannot deadlock with a purge.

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
  turned on. [AM-11] The published text is also what the site shows: before the
  flag is turned on, every pod SHALL run a release that carries the change, and
  the `/privacy` page of that release SHALL be read and found to carry what this
  criterion and the next require. PRIVACY.md on the default branch alone does
  not meet this. [AM-9] "Enabled" and "turned on" here speak of deployments of
  the service, previews included, not of a test or bench process on synthetic
  data (`design.md`, "Open for the owner", item 3).
- [AM-7] The same text SHALL also say two things the design stores and the
  line above omits. First, a counter row per learner, UTC day and channel,
  holding the number of new sessions and of new items: "Clear history" does not
  remove it; it is removed with the account, or by the same opportunistic purge
  once it is older than two days, equally without a guaranteed deadline.
  Second, the option the learner selected, stored with each session answer;
  the selected option is not stored today. The owner SHALL see this wording
  before the PRIVACY.md change merges, because the merge publishes it in the
  repository and [AM-11] the next release publishes it on the site.

Performance and compatibility
- Server time for a web answer submit SHALL be p95 <= 200 ms from request to
  response, network excluded, on 200,000 synthetic attempts with 15 concurrent
  learners. Host end-to-end p95 <= 1 s is A5's separate measure.
- THE SYSTEM SHALL add no service, pool, worker, cron or model call.
- [AM-6] THE web adapter SHALL limit requests to the five
  `/api/practice-sessions` routes, counted together, to 600 a minute per client
  address and 60 a minute per signed-in learner, and SHALL change no existing
  limit. The owner approves the two values with the digest of this text.
- [AM-9] THE web adapter SHALL refuse with `invalid_input` a request body over
  8 KiB and SHALL send `Cache-Control: no-store` with every response of the five
  routes. It SHALL answer each successful operation with 200 and the body that
  `design.md`, "Session operations and conflict contract", names. IF a session
  route cannot get a pool connection in time, meets a deadlock or serialization
  failure again after its one retry, or loses or is refused its database
  connection THEN it SHALL answer `temporarily_unavailable`.
- [AM-9] THE web adapter SHALL serve the five operations on five fixed method
  and path pairs with no session id in a path (`design.md`, "Implementation
  clarifications", line 2; "Open for the owner", item 9: the recommended
  option, pending the owner's approval of the digest), and SHALL page results by
  item position, at most 10 items a page (line 15).
- WHILE `ACADEMY_SESSIONS` is off THE SYSTEM SHALL behave as at the pinned SHA;
  only the clear-history transaction differs, with the same visible result.
  [AM-9] The result is the same whenever the clear completes. One refusal is
  new: IF any lock wait of the clear, for its two locks or for a row that it
  deletes, lasts longer than 5 s THEN it SHALL delete nothing and answer
  `temporarily_unavailable` (503); the clear as a whole may take longer.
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

[AM-10] The amendment of 2026-12-05 adds `design.md`, "Open for the owner": the
additive DDL, the new limits of the five routes, the privacy wording, the
readings with a visible effect and the release holds, which a GO on the digest
of the amended text approves; one point that is not adopted; and seven choices
with options and a recommendation (the "Content change" report against the
pre-answer rule, a broken bundle at boot, where a session id travels, what
raises `sessionVersion`, what the filters select, how far a submit key
reaches, which finish time a late stored expiry records). The text states the
recommended option of each, so the digest can be approved as it stands only with
that answer to all seven.
