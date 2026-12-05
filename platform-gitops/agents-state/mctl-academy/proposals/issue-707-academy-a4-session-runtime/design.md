# Design: issue-707-academy-a4-session-runtime

Pinned: mctl-academy `5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d` (cited lines unchanged since
`5dc6c78`). Evidence rows are in
`requirements.md`. Provider lines are from the installed `@better-auth/oauth-provider` and
`@better-auth/cimd` 1.7.29 dist files (`A` = `authorize-BNRNu0Vn.mjs`). Nothing here is
implemented or tested.

## Shape and A4 boundary

One module in the Hono monolith, `server/academy/session/`: `question-bank.mjs` (loads
`server/generated/eligible-bundle.json` with the manifest check of `catalog.mjs`, fail closed),
`policy.mjs`, `store.mjs`, `service.mjs` (the only writer). Adapters hold no rules. The A4
adapter is the web one: `/api/practice-sessions` (cookie session, `requireSameOrigin` on
writes) and the client recording boundary below. `/api/attempts`, guest practice, `/mcp` and
`/mcp/me` are unchanged.

A4 ends at the domain and the web adapter, practice first, plus the design of scopes and of the
conflict contract (owner-approved split, mctlhq/.github#459 and the #707 handoff). The later
**required** milestone `a4-mcp` has no issue bound and needs a binding and a separate
authorization. It holds the MCP session tools on `/mcp/me` (two **read** tools; start, submit
and finish stay deferred), the wiring of scope step-up and re-consent, and the authorization
checks on that surface. Their design is kept below and marked `a4-mcp`; it is not built or
accepted in A4. Under D2, A5 cannot offer scored in-card answering. Rejected: a separate
service, client-synced session blobs, event sourcing on `attempts`.

## Web adapter and the local progress log

Today a first answer is recorded through the local progress log, which posts to `/api/attempts`,
and on reconnect the client backfills the latest local attempt per question
(`client/src/services/progressStore.ts:490-533`). The server inserts an attempt without an
idempotency key (`server/db.mjs:126-154`). Both references are a source review at mctl-academy
`ea93e325845f56cf299542dce9e2b0b33bdce7a3`. From it follows a design risk: a session answer that
also entered that path could be inserted twice. Nothing was reproduced at run time or fixed.

- For a session-backed answer, submit on `/api/practice-sessions` is the only write. The client
  does not route it through the legacy recording call and never holds it as an unsynced log row,
  neither before the request, nor while it is in flight, nor after a timeout or unknown outcome
  (the retry reuses the same idempotency key).
- If the client records it locally, it does so only from server feedback: the server
  `attemptedAt`, marked already synced, no POST, deduplicated on (`questionId`, `attemptedAt`).
  So backfill never picks it up, and a lost response is recovered by retry or server sync.
- Guests and the old SPA keep the legacy flow unchanged, including backfill after sign-in.

PR2 delivers the routes and this recording boundary, tested together (T22). It does not move the
practice screen to sessions; that stays in A6 (D6), which uses the boundary.

## State machine

```
(none) --start--> active --submit/skip (version+1)--> active
active --no pending item left--> finished(completed)
active --finish--> finished(ended_by_learner | content_unavailable)
active --replace (web)--> finished(replaced)
active --expires_at passed--> finished(expired)          finished is terminal
item: pending -> answered | skipped;   pending --(derived, not stored)--> withdrawn
```

The current item is the lowest pending position that is available in this pod's bundle. If
items are pending but none is available, the session stays `active` with `currentItem:null`,
`blocked:"all_remaining_withdrawn"`. Exits are explicit: finish (reason `content_unavailable`)
or replace on the web. Nothing finishes it automatically, so a bundle skew or rollback cannot
destroy it. Practice: immediate feedback, one answer per item, `expires_at` = last write + 30
days; a read reports `expired`, the next write persists it. `mock_exam` is reserved: the tables
allow a selected option without an attempt and require `expires_at`.

## Two revisions: the client never gets a function of the key

- `questionRevision` (sent to clients) = SHA-256 of canonical `{id, course_id, domain, stem,
  options:[{id,text}]}`, options sorted by id. It excludes `correct`.
- `content_mac` (stored, never sent) = HMAC over the same fields plus `correct`, key derived by
  HKDF from `BETTER_AUTH_SECRET`. Rotating that secret makes open items unavailable.

An item is **unchanged** only if it is eligible and both match. The bundle manifest hash covers
the keys, so `bank_version` is stored but no longer sent. Option order is random per session.
Separate content finding: option `a` is correct in 159 of 315 published questions at the pinned
SHA (b 59, c 48, d 49), and clients see option ids; file it against content.

## Data model (one additive migration)

```sql
CREATE TABLE academy_session (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  mode text NOT NULL CHECK (mode IN ('practice','mock_exam')),
  course_id varchar(64) NOT NULL,
  domain_id varchar(32),                    -- optional practice domain (D13)
  filter text NOT NULL CHECK (filter IN ('remaining','mistakes','all')),
  status text NOT NULL CHECK (status IN ('active','finished')),
  finished_reason text CHECK (finished_reason IN
    ('completed','ended_by_learner','content_unavailable','replaced','expired')),
  version integer NOT NULL DEFAULT 1,
  bank_version char(64) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL, finished_at timestamptz,
  score_correct smallint, score_denominator smallint, withdrawn_count smallint,
  CHECK ((status='finished') = (finished_reason IS NOT NULL)),
  CHECK ((status='finished') = (score_denominator IS NOT NULL)));
CREATE UNIQUE INDEX academy_session_one_active
  ON academy_session (user_id, course_id, mode) WHERE status='active';
CREATE INDEX academy_session_expiry ON academy_session (expires_at);

CREATE TABLE academy_session_item (
  session_id uuid NOT NULL REFERENCES academy_session(id) ON DELETE CASCADE,
  position smallint NOT NULL, question_id varchar(255) NOT NULL,
  question_revision char(64) NOT NULL, content_mac char(64) NOT NULL,
  option_order text[] NOT NULL,
  selected_option_id varchar(8), correct boolean,
  attempt_id uuid UNIQUE REFERENCES attempts(id) ON DELETE CASCADE,
  skipped_at timestamptz, answered_at timestamptz,
  answered_via text CHECK (answered_via IN ('web','mcp')), client_id text,
  action_key uuid, action_hash char(64),
  PRIMARY KEY (session_id, position),
  UNIQUE (session_id, question_id), UNIQUE (session_id, action_key),
  CHECK (attempt_id IS NULL OR selected_option_id IS NOT NULL),
  CHECK (skipped_at IS NULL OR selected_option_id IS NULL));

CREATE TABLE academy_session_start (        -- one row per accepted start, resumed ones too
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  start_key uuid NOT NULL, start_hash char(64) NOT NULL,
  session_id uuid NOT NULL REFERENCES academy_session(id) ON DELETE CASCADE,
  resumed boolean NOT NULL, PRIMARY KEY (user_id, start_key));
CREATE TABLE academy_session_quota (
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  day date NOT NULL, channel text NOT NULL CHECK (channel IN ('web','mcp')),
  sessions integer NOT NULL, items integer NOT NULL,
  PRIMARY KEY (user_id, day, channel));
```

Plus a statement-level `AFTER DELETE ON attempts ... REFERENCING OLD TABLE` trigger deleting
the sessions of the affected learners. No column of `attempts` changes. `SET LOCAL
lock_timeout='5s'` in the migration. No grant to `academy_readonly`. `down` drops the trigger,
function and tables only.

Score at finish is stored once: denominator = items not withdrawn at that moment; answered
items always count. Results never recompute it.

## Web write transaction (submit)

1. Before it: input validation. 2. `BEGIN; SET LOCAL statement_timeout='2s'; SET LOCAL
lock_timeout='1s';`
3. `pg_try_advisory_xact_lock(<learning class>, hashtext(user_id))`; not taken: `session_busy`.
4. `SELECT 1 FROM "user" WHERE id=$1 FOR KEY SHARE`.
5. Session `FOR UPDATE` with `user_id` predicate, then items.
6. Replay: equal `action_key` and `action_hash` returns that item's projection and the current
   snapshot, `replayed:true`; a different hash is `idempotency_conflict`. `action_hash` =
   SHA-256 of canonical JSON `{sessionId, expectedSessionVersion, questionId, questionRevision,
   action, optionId|null}` (key and receipt excluded).
7. Finished or expired; version; `questionId` is current; item unchanged; option id.
8. Insert the attempt (`attempted_at=clock_timestamp()`, domain and correctness from the
   bank), update item and session, `COMMIT`.

The deferred MCP write (`a4-mcp`) replaces step 4 with
`academy_oauth_lock_consent(user, client, scopes)`, which takes, in the order of migration 1755400000000 (`:43,79-111`): user, client, shared pair
advisory lock, consent. So the full order is learner advisory, user, client, pair advisory,
consent, session. `P0001` maps to `invalid_token`; `55P03` and `57014` map to
`temporarily_unavailable`; 40P01/40001 retry once. No path holds one pool connection while
asking for another.

Start runs steps 2-4 (waiting, not trying, is acceptable for clear history only). A repeated
`start_key` with equal hash returns its recorded session (current snapshot, same `resumed`);
unequal hash is `idempotency_conflict`; this holds for resumed starts too (`start_hash` = SHA-256 of
canonical `{courseId, mode, filter, size, domainId|null, replace|null}`, defaults filled in). If the session was
erased or purged the receipt is gone and the start is new. Otherwise: return the active session,
or check quota, read latest attempts on the same client (`db.mjs:322-330`), order unseen first,
shuffled. Replace is web only and requires `replace:{sessionId, expectedSessionVersion}`.

Caps per learner per UTC day, per channel: MCP 20 new sessions and 200 new items (D7), web per
D12; beyond them `daily_limit_reached`.
Clearing history does not reset them. They slow extraction and do not prevent it: over days an
account can be shown the whole bank, which is already public in the web bundle.

Resumed starts keep at most 20 receipts per session: recording another deletes the oldest resumed
one, so an older resumed key is treated as new. The creating receipt is never dropped.

Each start also purges, with `FOR UPDATE SKIP LOCKED`, up to 20 sessions of **any** learner that
finished or expired more than 90 days ago, except unfinished `mock_exam` rows (their retention is
A7's), and quota rows older than 2 days. No cron; so there is
no guaranteed deletion deadline when nobody starts sessions, and PRIVACY.md must say so.

Latency and capacity are **unmeasured**: roughly ten statements per submit on one app
connection (pool 6; bearer check on the auth pool 4; role limit 30 unchanged). T14 measures the
web path; T21 the MCP read tools in `a4-mcp`.
For A5: the 600/min `/mcp/me` limit is shared by all users behind one vendor egress address.

## Required before PR1 merges (for A7 rollback)

No A4 release creates a mock row, but a rollback from A7 can meet one. `service.mjs` checks the
stored mode after the ownership check: get (by id or course), submit, finish and results answer
`mode_not_available` with no snapshot, no item and no write, and never apply practice projections.
The purge skips unfinished `mock_exam` rows. Clear history and account deletion still delete them.
Both are tested (T1) and the PR1 release is the floor for any later mock rows.

## Content change: what replay and results may show

| Item state | Unchanged | Changed or gone |
| --- | --- | --- |
| answered | stem, options, selection, outcome, key, explanations, sources, `attemptedAt` | `{position, questionId, selectedOptionId, correct, attemptedAt, contentChanged:true}` |
| skipped | `{position, questionId, status:"skipped"}` | same plus `contentChanged:true` |
| pending, any session state | `{position, questionId, status:"unanswered"}` | `{position, questionId, status:"withdrawn", contentChanged:true}` |

This applies to replay feedback and to results of active, finished and expired sessions. Only
`currentItem` of an active session carries text of an unanswered item. Past attempts stay.
A changed current item yields `question_unavailable`; reads offer the next one and persist
nothing.

## Tools (`a4-mcp` surface) and the shared contract

The tool schemas and annotations are `a4-mcp` design; A4 registers none of them. The snapshot,
submit result, results shape, error codes and conflict contract are the shared domain contract
that A4 implements and the web adapter serves.

Common: `additionalProperties:false`, no user field, no top-level `oneOf`; cross-field rules
are checked by the server and answer `invalid_input`.

```json
{"academy_get_session": {"properties": {"sessionId":{"type":"string","format":"uuid"},
   "courseId":{"type":"string","pattern":"^[a-z0-9][a-z0-9-]{0,62}$"},
   "mode":{"enum":["practice","mock_exam"]}}},
 "academy_session_results": {"required":["sessionId"], "properties":{"sessionId":{"format":"uuid"},
   "cursor":{"type":"integer","minimum":0},"limit":{"type":"integer","minimum":1,"maximum":10}}},
 "DEFERRED academy_start_session": {"required":["courseId","idempotencyKey"], "properties":{
   "courseId":{"type":"string"},"mode":{"enum":["practice","mock_exam"]},
   "domainId":{"type":"string","pattern":"^domain-[1-9][0-9]*$"},
   "filter":{"enum":["remaining","mistakes","all"]},
   "size":{"type":"integer","minimum":1,"maximum":50},"idempotencyKey":{"format":"uuid"}}},
 "DEFERRED academy_submit_answer": {"required":["sessionId","expectedSessionVersion",
   "questionId","questionRevision","action","idempotencyKey"], "properties":{
   "sessionId":{"format":"uuid"},"expectedSessionVersion":{"type":"integer","minimum":1},
   "questionId":{"type":"string","pattern":"^q-[a-z0-9]{12}$"},
   "questionRevision":{"type":"string","pattern":"^[0-9a-f]{64}$"},
   "action":{"enum":["answer","skip"]},"optionId":{"enum":["a","b","c","d"]},
   "idempotencyKey":{"format":"uuid"},
   "viewReceipt":{"type":"string","maxLength":256}}},
 "DEFERRED academy_finish_session": {"required":["sessionId","expectedSessionVersion"],
   "properties":{"sessionId":{"format":"uuid"},"expectedSessionVersion":{"type":"integer"}}}}
```

`get` takes exactly one of `sessionId` or `courseId`. `snapshot` = `{sessionId, mode,
courseId, domainId, filter, status, finishedReason?, blocked?, sessionVersion, expiresAt,
counts:{total,answered,correct,skipped,withdrawn,remaining}, currentItem: null | {position,
questionId, questionRevision, domainTitle, stem, options:[{id,text}]}}`. Submit returns
`{feedback, snapshot, replayed}` (feedback per the table, with the server `attemptedAt` serialized
as `server/routes/attempts.mjs` serializes it; null for a skip). Results returns
`{summary, items[], nextCursor}`. No resume tool: start returns the active session, get finds it
by course.

| Tool | readOnly | destructive | idempotent | openWorld | scope |
| --- | --- | --- | --- | --- | --- |
| get, results (`a4-mcp`) | true | false | true | false | practice.read |
| start (deferred, no replace) | false | false | true | false | read + write |
| submit (deferred, app only) | false | false | true | false | read + write |
| finish (deferred) | false | true | true | false | read + write |

Errors keep `typedError`. With a snapshot: `version_conflict`, `stale_item`,
`question_unavailable`, `session_finished`, `item_already_answered`. Without: `not_found`,
`invalid_input`, `unknown_option`, `mode_not_available`, `no_eligible_questions`,
`daily_limit_reached`, `idempotency_conflict`, `session_busy`, `temporarily_unavailable`.

**A6 contract:** a snapshot is built only after the ownership check by the serializer of `get`.
A conflict writes nothing; the client replaces its state, says the session moved and waits for a
new choice; it never resends. Web answers 409 with the same body. An unreadable store is
`temporarily_unavailable`, never empty or finished.

## Learner authority: the #634 gate is not met

MCP Apps 2026-01-26 requires a host to hide `visibility:["app"]` tools from the model. The
server sees the same bearer and `tools/call` whether a view, a model or a script sent it, and
client capabilities are self-declared. Visibility and annotations are not authorization.

The gate carried from #634 (comment 7232253009) requires server-verifiable learner confirmation
bound to user, session, question, option and version with expiry and replay protection, or
scored agent writes disabled. **No MCP mechanism proposed here meets it.** A *view receipt*
(result `_meta["ai.mctl.academy/viewReceipt"]`, returned as the `viewReceipt` argument; HMAC
over user, client, session, position, version, revision, expiry) shows only that the caller saw
that result's `_meta`. It is not bound to the chosen option and proves no gesture.

So the owner decided D2: no scored writes over MCP; the learner submits on Academy's signed-in
same-origin web page. A later alternative (D2 b) in which MCP records an unscored proposed
choice, and only a web action under the cookie session creates the attempt, before any
feedback, is not part of that decision and needs its own amendment. Withholding keys is
spoiler protection only: they are public in the repository and web bundle.

## Scopes, step-up, CIMD and rollback

This is A4's scope design. Its wiring (provider options, hooks, consent and step-up, per-tool
checks, operator commands, the scope floor and its rollback) is `a4-mcp`.

Proposed, created and granted by nobody yet: `academy:practice.read` first;
`academy:practice.write` only if D2 later allows MCP writes. `academy:progress.read` stays the
`/mcp/me` baseline and is never widened.

Provider facts that shape the migration:

- AS metadata `scopes_supported` is `advertisedMetadata.scopes_supported ?? scopes`
  (`A:3464`); `tests/academy-mcp-auth-provider.test.mjs:40` pins the baseline.
- A CIMD row stores `clientRegistrationDefaultScopes ?? scopes` union the allowed scopes; the
  document's own `scope` is overwritten (`A:5185-5187,5589-5592`). Every re-persist of fetched
  metadata rewrites it (`A:5623-5640`; cimd `index.mjs:937,963-993`), including, by reading,
  the first resolution after a process starts.
- An authorize without `scope` takes all of `client.scopes` (`A:8793-8805`).
- Refresh validates the token's scopes against the client row (`A:2509-2518`).

Configuration, behind its own latch `ACADEMY_PRACTICE_SCOPES=on`: provider `scopes` = baseline
plus practice; `advertisedMetadata.scopes_supported` = baseline;
`clientRegistrationDefaultScopes` = baseline; `clientRegistrationAllowedScopes` = practice (so
**every** CIMD row, both trusted origins, may request it; consent is still required); an
authorize before-hook fills a missing `scope` with the baseline and, while the MCP tools flag is
off, refuses only widening: a practice scope not already in the signed-in learner's consent for
this client is refused, one already consented stays allowed. Without a signed-in session the
request goes on to login and is checked on return. PRM and the 401 challenge keep the invariants. Operator rows
are frozen and a changed spec is `conflict` (`oauth-client-store.mjs:126-133`), so they need a
new reviewed operation updating `scopes` and `specDigest` together (D5).

**Step-up must not revoke.** Accepting consent *replaces* the stored scopes with the requested
set (`A:260-285`), and `academy_oauth_consent_narrowed`
(`migrations/1755300000000_oauth-revocation.mjs:141-151`) revokes the whole pair unless the new
set is a superset. The 403 challenge therefore lists the union of baseline (with
`offline_access`), what this (user, client) has consented, and what the tool needs; the verifier
query returns the consented scopes. Authorize skips consent when the request is covered
(`A:8884-8903`), so a plain baseline re-login does not narrow. Residual: a client that sends
`prompt=consent` with fewer scopes, or a disjoint new set, or a learner who unticks, narrows and
signs out every device of that client. The consent page must say so. The next union step-up
widens again; a host that always forces a narrow consent is recorded unsupported by A2.
Effective scopes = token scopes intersected with consent.

**Rollback.** Turning the tools off keeps the latch on: grants and refresh keep working, new
practice consents are refused. The release carrying the latch is the rollback floor and must run
on every pod before the first practice grant. Going below it, or turning the latch off, first
requires revoking every pair whose consent includes a practice scope (a new operator command;
`scripts/oauth-client.mjs:63` has only create, disable, list). Skipping this lets an older image
narrow CIMD rows, after which those refresh tokens fail `invalid_scope` and progress reading is
lost too until the learner reconnects.

Consent labels, per-scope copy and PRIVACY.md change: "cannot read your answers, the questions"
is false for a practice grant. Sessions survive disconnect; `client_id` is plain text.

## Erasure and revocation

New `deleteUserAttempts`: take the learner advisory lock (waiting, 5 s), delete sessions
(receipts and items cascade) and attempts in one transaction. Account deletion cascades.
On the MCP surface (`a4-mcp`), revocation refuses the next read in `bearer.mjs`.

The retention statement of D9, including that there is no guaranteed deletion deadline, is part
of A4: PRIVACY.md says it before `ACADEMY_SESSIONS` is turned on. The practice-grant consent
copy is `a4-mcp`.

The trigger is a partial backstop for old images only. An old image's clear removes sessions
only if it deleted at least one attempt: sessions with an answer are always covered, but sessions
with only skipped or unanswered items survive (no answers, until purge or account deletion). With
old and new pods mixed, an old pod's clear can miss an attempt a new pod is committing, as two web
writes can today. Hence ordering: `ACADEMY_SESSIONS` stays off until every pod runs the release
with the new clear; on rollback turn it off, wait for all pods, then roll the image.

## Threat model

| Threat | Control | Residual |
| --- | --- | --- |
| IDOR, guessing | identity from token/session; uniform `not_found` | none known |
| Key leak before answer | keyless revision; one projection; metamorphic test | keys public elsewhere |
| Model or script answers | no MCP writes (D2) | web session automation, as today |
| Replay, reorder, stale card | key and canonical hash, version, item identity | none known |
| Scope creep or lockout | baseline metadata, scope hook, union challenge, floor | CIMD rows all allowed; forced narrow consent |
| Revoke or erase race | bearer per call; learner lock; cascades; ordering | old-image cases above |
| Withdrawn or changed content | eligibility, two revisions, projection table | pod skew during rollout |
| Extraction, flooding | daily caps, page limit, rate limits, try-lock | whole bank over days |
| Log leakage | method, path, status, code only | none known |
| CSRF | same-origin check, SameSite | as today |
| Content redistribution | D3: no question-bank payload to hosts without written authorization | host retention uncontrolled |

## Rollout and GO/NO-GO

Flags, exactly `on` or off. A4: `ACADEMY_SESSIONS` (domain, web routes). Order: R1 migration,
domain and new clear, off; R2 web routes. `a4-mcp`: `ACADEMY_PRACTICE_SCOPES` (latch) and
`ACADEMY_MCP_SESSION_READ` (requires both other flags and `ACADEMY_MCP_AUTH`), in the order F
scope latch, then MCP read. Tables stay on rollback; `down` only by owner decision. Prove the old
image boots with the newer migration recorded.

- GO now: independent re-review of this proposal.
- NO-GO A4 implementation (PR1-2): until A2 is done, the independent proposal review is
  complete, the proposal is verified to match the recorded D1-D13 and the owner gives a fresh
  approval bound to the content digest. The recorded decisions are not that approval. Review of
  a later implementation PR is separate and satisfies neither.
- NO-GO `a4-mcp`: pending an issue binding and a separate authorization, which the recorded
  decisions do not give; wiring follows D1, D4, D5 and D11, within D2 and D3.
- NO-GO MCP read activation (`a4-mcp`): without D3 written authorization (or, for a separately
  approved pilot, its small explicitly licensed set with the eligibility and evidence checks),
  consent copy and PRIVACY.md, the step-up and CIMD/rollback tests, floor on all pods, #672
  observability.
- NO-GO MCP scored write: excluded by D2.
- Stop and roll back on any isolation violation, pre-answer key leak, unconsented access or an
  unplanned revocation of existing grants.

## Owner decisions

D1-D13 are recorded owner decisions. D2 and D3 are stated below as decided. For the others,
owner `mashkovd` recorded on #707 on 2026-12-05
([comment](https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193)):
"A4: D1, D4-D13 as recommended." D6-D10, D12 and D13 shape A4; D1, D4, D5 and D11 belong to
`a4-mcp`. These decisions settle design choices only. They authorize no implementation, no
`a4-mcp` work, no scope or client change and no live action, and they replace neither the
independent proposal review nor the fresh digest-bound owner approval.

1. D1 Scopes, **decided**: only `practice.read`, not read and write and not one combined scope;
   nothing is created under this decision. Reusing `progress.read` breaks consent.
2. D2 MCP answers, **decided**: no scored writes over MCP; the learner submits on Academy's
   signed-in same-origin web page. A view receipt on allowlisted hosts (a) would require waiving
   the #634 gate, and a web-confirmed proposed choice (b) would require its own amendment;
   neither is adopted.
3. D3 Question text in third-party hosts, **decided**: the Academy question-bank payload is not
   sent to hosts without written authorization (explicit written permission from the copyright
   holder, or a `content/LICENSE` clause covering authenticated display in hosts, with the daily
   caps). A separately approved pilot may use a small explicitly licensed set with the existing
   eligibility and evidence checks; this proposal approves no pilot and picks no set. Without
   either, MCP read stays off.
4. D4 **Decided**: practice scopes are advertised only in the per-tool 403.
5. D5 Clients, **decided**: CIMD is all rows or none, and the choice is all, read scope only,
   after the floor; operator rows by explicit per-client update with a new `specDigest`, never
   bulk.
6. D6 **Decided**: web routes in A4, practice screen switched in A6.
7. D7 **Decided**: size default 10, max 50, `remaining`, caps 20 sessions and 200 items a day.
8. D8 **Decided**: all four explanations after the first answer.
9. D9 **Decided**: expiry after 30 idle days; purge 90 days after finish or expiry,
   opportunistically at any start, disclosed as having no guaranteed deadline.
10. D10 **Decided**: disconnect keeps sessions.
11. D11 **Decided**: the rollback floor and revoke-before-downgrade procedure are adopted.
12. D12 Web quota (asked by A6 as A6-D3), **decided**: a separate web ceiling of 40 sessions and
    1,000 items a day, counted in `academy_session_quota.channel`, not shared D7 caps and not
    none. The public web bundle already holds every question and key, so the extraction caps buy
    nothing against a cookie session.
13. D13 Optional practice domain (A6-D4), **decided**: `domain_id` and `domainId` on start and
    snapshot are added in PR1, one active session per (user, course, mode) unchanged.
    Separately from the A4 decisions, the same owner comment records "A6: D2, D5-D8 as
    recommended." The A6 design (`issue-709-academy-a6-cross-host-resume/design.md`) recommends
    for A6-D8: accept the loss of parallel per-filter and per-domain queues for the first
    version (replace to switch) and say so in the replace notice. So one active session per
    (user, course, mode) is retained. Any later choice of parallel queues needs a separate
    amendment before the unique index changes.
