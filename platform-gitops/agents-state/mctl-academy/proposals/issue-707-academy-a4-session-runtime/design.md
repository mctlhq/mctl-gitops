# Design: issue-707-academy-a4-session-runtime

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Evidence rows are in
`requirements.md`. Provider lines are from the installed `@better-auth/oauth-provider` and
`@better-auth/cimd` 1.7.29 dist files (`A` = `authorize-BNRNu0Vn.mjs`; the pinned versions are
unchanged in `package.json`, the dist lines were not re-read for this amendment). Nothing here is
implemented or tested.

## Shape and A4 boundary

One module in the Hono monolith, `server/academy/session/`: `question-bank.mjs` (loads
`server/generated/eligible-bundle.json` with the manifest check of `catalog.mjs`, fail closed),
`policy.mjs`, `store.mjs`, `service.mjs` (the only writer). Adapters hold no rules. A4 delivers
one adapter: `/api/practice-sessions` (web, cookie session, `requireSameOrigin` on writes).
`/api/attempts`, guest practice, `/mcp` and `/mcp/me` are unchanged.

A4 ends at the domain, the web adapter and the scope and conflict-contract design. The MCP
adapter is #746 (section "Tracked by #746"). The domain keeps the seams it needs (`mode`,
channel, `client_id`, idempotency, typed errors) so #746 adds no second engine. Rejected: a
separate service, client-synced session blobs, event sourcing on `attempts`.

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
Separate content finding: option `a` is correct far more often than the others and clients see
option ids ("Still open", item 4).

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

No path holds one pool connection while asking for another. `40P01`/`40001` retry once; `55P03`
and `57014` map to `temporarily_unavailable`. The lock order an MCP write would need is under
"Tracked by #746".

Start runs steps 2-4 (waiting, not trying, is acceptable for clear history only). A repeated
`start_key` with equal hash returns its recorded session (current snapshot, same `resumed`); unequal
hash is `idempotency_conflict`; this holds for resumed starts too (`start_hash` = SHA-256 of
canonical `{courseId, mode, filter, size, domainId|null, replace|null}`, defaults filled in). If the
session was erased or purged the receipt is gone and the start is new. Otherwise: return the active
session, or check quota, read latest attempts on the same client (`db.mjs:322-330`), order unseen
first, shuffled. Replace is web only and requires `replace:{sessionId, expectedSessionVersion}`.

Caps per learner per UTC day, per channel: web 40 new sessions and 1,000 new items (D12); MCP 20
and 200 (D7), exercised only once an MCP start exists; beyond them `daily_limit_reached`. Size
defaults to 10, maximum 50, filter `remaining` (D7). Disconnecting an app keeps sessions (D10).
Clearing history does not reset them. They slow extraction and do not prevent it: over days an
account can be shown the whole bank, which is already public in the web bundle.

Resumed starts keep at most 20 receipts per session: recording another deletes the oldest resumed
one, so an older resumed key is treated as new. The creating receipt is never dropped.

Each start also purges, with `FOR UPDATE SKIP LOCKED`, up to 20 sessions of **any** learner that
finished or expired more than 90 days ago, except unfinished `mock_exam` rows (their retention is
A7's), and quota rows older than 2 days. No cron; so there is
no guaranteed deletion deadline when nobody starts sessions, and PRIVACY.md must say so.

Latency and capacity are **unmeasured**: roughly ten statements per submit on one app
connection (pool 6; role limit 30 unchanged). T14 measures.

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
nothing. Feedback carries all four explanations after the first answer (D8).

## Session operations and conflict contract

Operations of the domain: start (with replace on the web), get, submit (answer or skip), finish,
results. `get` takes exactly one of `sessionId` or `courseId`. `snapshot` = `{sessionId, mode,
courseId, domainId, filter, status, finishedReason?, blocked?, sessionVersion, expiresAt,
counts:{total,answered,correct,skipped,withdrawn,remaining}, currentItem: null | {position,
questionId, questionRevision, domainTitle, stem, options:[{id,text}]}}`. Submit takes
`{sessionId, expectedSessionVersion, questionId, questionRevision, action, optionId?,
idempotencyKey}` and returns `{feedback, snapshot, replayed}` (feedback per the table, with the
server `attemptedAt` serialized as `server/routes/attempts.mjs` serializes it; null for a skip).
Results returns `{summary, items[], nextCursor}`. No resume operation: start returns the active
session, get finds it by course.

Errors are typed codes. With a snapshot: `version_conflict`, `stale_item`,
`question_unavailable`, `session_finished`, `item_already_answered`. Without: `not_found`,
`invalid_input`, `unknown_option`, `mode_not_available`, `no_eligible_questions`,
`daily_limit_reached`, `idempotency_conflict`, `session_busy`, `temporarily_unavailable`.

**A6 contract:** a snapshot is built only after the ownership check by the serializer of `get`.
A conflict writes nothing; the client replaces its state, says the session moved and waits for a
new choice; it never resends. Web answers 409 with the same body. An unreadable store is
`temporarily_unavailable`, never empty or finished.

## Scope design

Design only; A4 creates, advertises and grants nothing.

| Operation | Least privilege |
| --- | --- |
| get, results | `academy:practice.read` (D1: the only scope to create now, and only with #746) |
| start, submit, finish over MCP | would need read plus `academy:practice.write`; no such tool while D2 holds, and the scope is not created |
| web routes | cookie session and same-origin check; no OAuth scope |

`academy:progress.read` stays the `/mcp/me` baseline and is never widened (reusing it breaks
consent). Practice scopes are advertised only in the per-tool 403 (D4). No grant gains a scope
without a consent screen, and no write scope is pre-granted.

## Erasure

New `deleteUserAttempts`: take the learner advisory lock (waiting, 5 s), delete sessions
(receipts and items cascade) and attempts in one transaction. Account deletion cascades.
Revocation on the MCP surface is #746.

The trigger is a partial backstop for old images only. An old image's clear removes sessions
only if it deleted at least one attempt: sessions with an answer are always covered, but sessions
with only skipped or unanswered items survive (no answers, until purge or account deletion). With
old and new pods mixed, an old pod's clear can miss an attempt a new pod is committing, as two web
writes can today. Hence ordering: `ACADEMY_SESSIONS` stays off until every pod runs the release
with the new clear; on rollback turn it off, wait for all pods, then roll the image.

## Threat model

MCP-only rows are under "Tracked by #746".

| Threat | Control | Residual |
| --- | --- | --- |
| IDOR, guessing | identity from web session; uniform `not_found` | none known |
| Key leak before answer | keyless revision; one projection; metamorphic test | keys public elsewhere |
| Replay, reorder, stale client | key and canonical hash, version, item identity | none known |
| Erase race | learner lock; cascades; ordering | old-image cases above |
| Withdrawn or changed content | eligibility, two revisions, projection table | pod skew during rollout |
| Extraction, flooding | daily caps, page limit, rate limits, try-lock | whole bank over days |
| Log leakage | method, path, status, code only | none known |
| CSRF | same-origin check, SameSite | as today |

## Rollout and GO/NO-GO

One flag, exactly `on` or off: `ACADEMY_SESSIONS` (domain, web routes). It is not enabled until
PRIVACY.md discloses server sessions, the 30 idle day expiry and the purge 90 days after finish or
expiry with no guaranteed deadline (D9), and the published text has been verified. Order: R1
migration, domain and new clear, off; R2 web routes. Tables stay on rollback; `down` only by owner
decision. Prove the old image boots with the newer migration recorded.

- GO now: independent re-review of this amended proposal.
- NO-GO implementation (PR1, PR2) until that review is resolved and the owner approves a fresh
  content digest. The earlier conditions "A2 done" (#705 closed) and "D6-D10, D12, D13 decided"
  are met.
- NO-GO any MCP session tool, scope, step-up or activation: not A4 (#746).
- Stop and roll back on any isolation violation, pre-answer key leak or unintended change to
  `/mcp`, `/mcp/me` or existing grants.

## Tracked by #746, not part of this proposal's implementation

This section keeps the host-surface design written before the 2026-12-05 split. It is input for
#746, not A4 work; #746 needs its own proposal or amendment, fresh review and approval. Within D2
and D3 #746 cannot be completed in full (its own text says so); changing a gate or a criterion is
an explicit owner decision.

D3 as decided: the gate applies to payloads from the Academy bank (questions, options,
explanations, excerpts) and needs written permission. A separately approved pilot may use a small,
explicitly licensed set that passes the same eligibility and evidence checks, with fresh consent
for any further learner data.

### MCP tools

A4's earlier revision planned two read tools on `/mcp/me` (`academy_get_session`,
`academy_session_results`) and specified start, submit and finish as deferred (D2).

Common: `additionalProperties:false`, no user field, no top-level `oneOf`; cross-field rules
are checked by the server and answer `invalid_input`; errors keep `typedError`.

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

| Tool | readOnly | destructive | idempotent | openWorld | scope |
| --- | --- | --- | --- | --- | --- |
| get, results | true | false | true | false | practice.read |
| start (deferred, no replace) | false | false | true | false | read + write |
| submit (deferred, app only) | false | false | true | false | read + write |
| finish (deferred) | false | true | true | false | read + write |

An MCP write would replace step 4 of the web write transaction with
`academy_oauth_lock_consent(user, client, scopes)`, which takes, in the order of migration
1755400000000 (`:43,79-111`): user, client, shared pair advisory lock, consent. So the full order
is learner advisory, user, client, pair advisory, consent, session; `P0001` maps to
`invalid_token`. The bearer check runs on the auth pool (4). The 600/min `/mcp/me` limit is shared
by all users behind one vendor egress address. The `~12-14 tools` guideline is not at risk:
`/mcp/me` registers three tools at the pinned SHA.

### Learner authority: the #634 gate is not met

MCP Apps 2026-01-26 requires a host to hide `visibility:["app"]` tools from the model. The
server sees the same bearer and `tools/call` whether a view, a model or a script sent it, and
client capabilities are self-declared. Visibility and annotations are not authorization.

The gate carried from #634 (comment 7232253009) requires server-verifiable learner confirmation
bound to user, session, question, option and version with expiry and replay protection, or
scored agent writes disabled. **No MCP mechanism proposed here meets it.** A *view receipt*
(result `_meta["ai.mctl.academy/viewReceipt"]`, returned as the `viewReceipt` argument; HMAC
over user, client, session, position, version, revision, expiry) shows only that the caller saw
that result's `_meta`. It is not bound to the chosen option and proves no gesture.

So D2 is decided: no scored MCP writes. The path forward, when wanted, is that the learner submits
the choice on a signed-in, same-origin Academy page; only that web action under the cookie session
creates the attempt, before any feedback. A design suggestion that has **not** been accepted by
any decision: MCP could record an unscored proposed choice for the web page to confirm. The flow
is not designed in detail and needs its own amendment. Withholding keys is spoiler
protection only: they are public in the repository and web bundle. The Codex review that agreed
with D2 states it tested no confirmation flow, no host mechanism for verifiable learner intent, no
OAuth step-up race and no live scored write.

### Scopes, step-up, CIMD and rollback

Scopes are those of "Scope design" above.

Provider facts that shape the migration:

- AS metadata `scopes_supported` is `advertisedMetadata.scopes_supported ?? scopes`
  (`A:3464`); `tests/academy-mcp-auth-provider.test.mjs:40` pins the baseline.
- A CIMD row stores `clientRegistrationDefaultScopes ?? scopes` union the allowed scopes; the
  document's own `scope` is overwritten (`A:5185-5187,5589-5592`). Every re-persist of fetched
  metadata rewrites it (`A:5623-5640`; cimd `index.mjs:937,963-993`), including, by reading,
  the first resolution after a process starts.
- An authorize without `scope` takes all of `client.scopes` (`A:8793-8805`).
- Refresh validates the token's scopes against the client row (`A:2509-2518`).

Configuration, behind its own latch `ACADEMY_PRACTICE_SCOPES=on`: provider `scopes` = baseline plus
practice; `advertisedMetadata.scopes_supported` = baseline; `clientRegistrationDefaultScopes` =
baseline; `clientRegistrationAllowedScopes` = practice (so **every** CIMD row, both trusted origins,
may request it; consent is still required); an authorize before-hook fills a missing `scope` with
the baseline and, while the MCP tools flag is off, refuses only widening: a practice scope not
already in the signed-in learner's consent for this client is refused, one already consented stays
allowed. Without a signed-in session the request goes on to login and is checked on return. PRM and
the 401 challenge keep the invariants. Operator rows are frozen and a changed spec is `conflict`
(`oauth-client-store.mjs:126-133`), so they need a new reviewed operation updating `scopes` and
`specDigest` together (D5).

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

### MCP threat rows

| Threat | Control | Residual |
| --- | --- | --- |
| Model or script answers | no MCP writes (D2) | web session automation, as today |
| Scope creep or lockout | baseline metadata, scope hook, union challenge, floor | CIMD rows all allowed; forced narrow consent |
| Revoke race | bearer per call; revocation refuses the next read in `bearer.mjs` | old-image cases above |
| Content redistribution | D3 gate before any bank text reaches a host | host retention uncontrolled |

### Flags, rollout and proposed tests

Flags, exactly `on` or off: `ACADEMY_PRACTICE_SCOPES` (latch) and `ACADEMY_MCP_SESSION_READ`
(requires the latch, `ACADEMY_SESSIONS` and `ACADEMY_MCP_AUTH`). Order after A4's R2: F scope
latch, then MCP read. Rollback: turn `ACADEMY_MCP_SESSION_READ` off; keep the latch on and stay at
or above release F; to go below, first run the practice-grant revoke with its own GO.

Local spikes before the scope floor, on provider and cimd 1.7.29: consent replace and narrowing;
authorize before-hook reading the session and consent, filling and refusing scopes; CIMD row
contents before and after refetch; old image on CIMD rows and refresh.

Scope floor work (earlier PR3): provider options, authorize hook, consent labels, per-scope copy,
PRIVACY.md and parity test; operator commands to update one client's scopes with `specDigest` and
to revoke practice grants; rollback runbook. Tests:
- T15 AS metadata, PRM and 401 challenge unchanged (existing T15a passes); authorize without
  scope yields baseline; latch off equals the pinned SHA.
- T16 step-up, both orders: baseline then step-up keeps an existing token and a second token of the
  client; step-up then baseline re-login without `prompt=consent` keeps practice consent; with
  `prompt=consent` or unticked scope the pair is revoked (asserted, documented); union challenge
  then widens without revoking. Shown to fail with its control reverted.
- T17 CIMD: row scopes after register and refetch; with the tools flag off a new practice scope is
  refused, an authorize covered by an existing practice consent still succeeds without narrowing,
  and the signed-out path is checked after login; simulated downgrade without revoke fails refresh,
  with the revoke step the learner can reconnect for progress; operator row update, and a stale
  create reports `conflict`.

MCP read work (earlier PR4): `academy_get_session`, `academy_session_results`, per-tool scope
check, effective scopes, union 403 challenge; LEGAL.md and licence text per D3. Tests:
- T18 baseline token gets 403 on both tools; no write tool is listed or callable; flag off leaves
  the tool list unchanged.
- T19 key recovery (T12) and IDOR over MCP, text, `structuredContent`, `_meta`.
- T20 revoke before a call, disabled client, expired token, deleted user.
- T21 p95 of both tools with bearer check.
- T22 D3 filter: with a pilot allowlist, a listed eligible item is served; an unlisted item, a
  session holding one unlisted item, a listed item that is no longer eligible, and an absent, empty
  or unreadable allowlist return no stem, option, explanation or excerpt in text,
  `structuredContent` or `_meta`. Must go red with the filter removed.

D3 filter: without written permission covering the bank, both read tools send bank payload only
through a server-side allowlist of the exact pilot question ids, applied after the same eligibility
and evidence checks as the web bundle, and fail closed as in T22. The pilot additionally needs its
own approval, an explicit licence for that set, and fresh consent for any further learner data.

MCP writes (deferred; need a D2 change): preconditions are the owner changing D2, A5 evidence from
a local or synthetic App, a proposal amendment (web confirmation, or an explicit waiver of the
#634 gate) and `practice.write` created by the owner. Tests include missing, forged or foreign view
receipt or confirmation, direct non-Apps call, consent lock against a held revocation.

NO-GO MCP read activation: without D3 written permission, or the separately approved licensed pilot
(small explicit set, same eligibility and evidence checks, fresh consent for further learner data)
with the T22 allowlist filter in place; without consent copy and PRIVACY.md, the step-up and
CIMD/rollback tests and the floor on all pods. The #672 observability condition of the earlier
revision is met (#672 closed 2026-12-02).

## Owner decisions

Decided 2026-12-05 by the repository owner, recorded on mctl-academy#707
(https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193). D2 and D3
were reviewed by Codex at the owner's request; every other listed decision was accepted as
recommended. None of this approves implementation.

| Id | Decision (decided) | Applies in |
| --- | --- | --- |
| D1 | Create only `academy:practice.read` now; reusing `progress.read` breaks consent | #746 |
| D2 | No scored writes over MCP. Codex: AGREE. Path forward when wanted: the learner submits the choice on a signed-in, same-origin Academy page | A4 (no MCP writes), #746, A5, A6, A7, A8 |
| D3 | No Academy question-bank payload (questions, options, explanations, excerpts) to AI hosts without written permission, changed as Codex proposed: a separately approved pilot may use a small, explicitly licensed set passing the same eligibility and evidence checks, with fresh consent for any further learner data | #746, A5, A8, #747 |
| D4 | Advertise practice scopes only in the per-tool 403 | #746 |
| D5 | CIMD rows all or none: all, read scope only, after the floor; operator rows by explicit per-client update with a new `specDigest`, never bulk | #746 |
| D6 | Web routes in A4; the practice screen is switched in A6 | A4, A6 |
| D7 | Size default 10, max 50, `remaining`; caps 20 sessions and 200 items a day (MCP channel) | A4 policy, #746 |
| D8 | All four explanations after the first answer | A4 |
| D9 | Expiry after 30 idle days; purge 90 days after finish or expiry, opportunistically at any start, disclosed as having no guaranteed deadline | A4 |
| D10 | Disconnect keeps sessions | A4, #746 |
| D11 | Adopt the rollback floor and revoke-before-downgrade procedure | #746 |
| D12 | Separate web ceiling of 40 sessions and 1,000 items a day, counted in `academy_session_quota.channel` (same decision as A6-D3) | A4 PR1 |
| D13 | Add the optional practice domain (`domain_id`, `domainId`) in PR1 (same decision as A6-D4); with A6-D8 accepted, one active session per (user, course, mode) is unchanged | A4 PR1 |

The milestone split that the same comment listed as open (Codex suggestion) was made later that day
by mctlhq/.github#459.

## Still open

1. The licensed pilot set under D3: which questions, whose written licence, which host and what
   fresh consent. Recommend defining nothing until #746 is selected; then a separate owner approval
   naming the exact question ids and licence.
2. #746 cannot be completed in full under D2 and D3. Recommend that, when selected, its proposal
   covers the read tools and the read scope first, and that the owner then decides explicitly
   whether the start, submit and finish criteria stay open or change.
3. The detailed web-confirmation flow of the D2 path forward. Recommend designing it only after A5a
   local evidence, as an amendment under #746.
4. Content finding, not a decision here: option `a` is correct in 159 of 315 eligible questions
   (b 59, c 48, d 49 at the pinned SHA). Recommend filing it against content.
