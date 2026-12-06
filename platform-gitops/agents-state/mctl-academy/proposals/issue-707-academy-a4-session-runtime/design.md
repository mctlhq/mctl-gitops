# Design: issue-707-academy-a4-session-runtime

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Evidence rows are in
`requirements.md`. Provider lines are from the installed `@better-auth/oauth-provider` and
`@better-auth/cimd` 1.7.29 dist files (`A` = `authorize-BNRNu0Vn.mjs`; the pinned versions are
unchanged in `package.json`, the dist lines were not re-read for this amendment). Nothing here is
implemented or tested.

Amended 2026-12-05 for gate 0.1 (`tasks.md`, "Gate 0"). Each change carries a tag `[AM-n]` where
it occurs; `tasks.md` lists the tags with the reason for each. Owner decisions D1-D13 are
unchanged. The amended text was revised the same day after re-review round 1, after the review of
its published head and after a review of that revision, and on 2026-12-06 after the reviews of the
head published then, after a review of the revision that answered them and after the reviews of the
head published next, all recorded under gate 0.1. Text marked as measured comes from local runs
with a draft schema and synthetic data, on PostgreSQL 16.16 and 17.11 (`tasks.md`, gate 0.3), for
the runs added after the review of the first published head on 17.12, and for the runs of
2026-12-06 on 16.16 and 17.12 with the SQL below over stub `"user"` and `attempts` tables. The
shipping migration and all code are still unwritten, and the provider dist lines were not re-read
for this amendment either.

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
or replace on the web. Apart from expiry ([AM-9]), nothing finishes it automatically, so a bundle
skew or rollback cannot destroy it. Practice: immediate feedback, one answer per item,
`expires_at` = last write + 30 days; a read reports `expired`, the next write persists it ([AM-3]:
a start is such a write, see "Web write transaction"). [AM-9] What raises `sessionVersion` besides
`submit/skip`: "Implementation clarifications", line 17; what a read of an expired session
returns: line 20; what the write that persists an expiry records: line 23. `mock_exam` is
reserved: the tables allow a selected option without an attempt and require `expires_at`.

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
  CHECK ((status='finished') = (score_denominator IS NOT NULL)),
  CHECK ((status='finished') = (finished_at IS NOT NULL)),         -- [AM-12]
  CHECK ((status='finished') = (score_correct IS NOT NULL)),       -- [AM-12]
  CHECK ((status='finished') = (withdrawn_count IS NOT NULL)),     -- [AM-12]
  UNIQUE (id, user_id));                                           -- [AM-14]
CREATE UNIQUE INDEX academy_session_one_active
  ON academy_session (user_id, course_id, mode) WHERE status='active';
CREATE INDEX academy_session_expiry ON academy_session (expires_at);
CREATE INDEX academy_session_user ON academy_session (user_id);              -- [AM-2]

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
  resumed boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),                 -- [AM-1]
  PRIMARY KEY (user_id, start_key),
  FOREIGN KEY (session_id, user_id)                                          -- [AM-14]
    REFERENCES academy_session (id, user_id) ON DELETE CASCADE);
CREATE INDEX academy_session_start_session                                   -- [AM-1]
  ON academy_session_start (session_id, created_at, start_key);
CREATE TABLE academy_session_quota (
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  day date NOT NULL, channel text NOT NULL CHECK (channel IN ('web','mcp')),
  sessions integer NOT NULL, items integer NOT NULL,
  PRIMARY KEY (user_id, day, channel));
CREATE INDEX academy_session_quota_day ON academy_session_quota (day);       -- [AM-14]
```

Plus a statement-level `AFTER DELETE ON attempts ... REFERENCING OLD TABLE` trigger deleting
the sessions of the affected learners. No column of `attempts` changes. `SET LOCAL
lock_timeout='5s'` in the migration. No grant to `academy_readonly`. `down` drops the trigger,
function and tables only.

[AM-1] `created_at`, with `start_key` as the tie-break, is the order of receipts: "oldest" and
"most recent" mean the order `(created_at, start_key)`, which is total within a session because a
session's receipts all belong to its owner ([AM-14], below) and the primary key makes
`start_key` unique within a learner. The default is
`clock_timestamp()`, the time of the insert, rather than `now()`, the start of the transaction.
`academy_session_start_session` serves that ordered read and every `WHERE session_id`: the
delete by session, the purge and the cascade from `academy_session`. Measured: one ordered
`DELETE` on a session with 25 resumed receipts, two of them with the same timestamp, removed
exactly the five oldest and kept the creating receipt.

[AM-2] `academy_session_user` serves the deletes by learner: clear history, the trigger and the
cascade from `"user"`. The partial unique index cannot, because it holds active
rows only. Measured on 5,000 synthetic learners, 20,000 sessions and 60,000 receipts, deleting
one learner's four sessions: with both added indexes an index scan on `academy_session_user`,
3.2 ms on PostgreSQL 17 and 5.4 ms on 16; without them a sequential scan of `academy_session`,
18.0 and 31.5 ms, most of it in the cascade to the receipts.
The purge is not one of these deletes: it selects sessions of any learner by time and deletes
them by id. `academy_session_expiry` serves that selection, which carries the condition on
`expires_at` of "Implementation clarifications", line 6, and `academy_session_start_session`
serves its cascade to the receipts. Measured on 500,000 synthetic sessions, 30 of them
purgeable, on PostgreSQL 16.16 and 17.12: with that condition the selection reads the expiry
index, under 0.2 ms on each; without it a sequential scan, 94 and 367 ms. [AM-14]
`academy_session_quota_day` serves the purge's selection of quota rows, which filters by `day`
across all learners. Measured on 1,020,100 quota rows, 100 of them stale: without that index the
selection reads the whole primary key, 145 and 275 ms; with it, 0.3 ms. A repeat on other
synthetic rows read the table sequentially instead, 45 to 49 ms, against under 0.1 ms with the
index. The purge as the code will write it is unmeasured; T8 asserts the plans of both
selections.

[AM-14] `UNIQUE (id, user_id)` on `academy_session` and the second foreign key of the receipts
make a receipt belong to the owner of its session. Without them the tables accept receipts of
two learners for one session, with the same `created_at` and `start_key` (shown locally), which
leaves the receipt order without a winner and lets the cascade of a purge reach a receipt of a
learner whose row it does not hold (line 6). The single-column reference of the earlier DDL
stays.

All of this is additive to the DDL of digest `sha256:5fd60543...5385`, on tables this migration
creates: one column (AM-1), three indexes (AM-1, AM-2, AM-14), one unique constraint and one
foreign key (AM-14) and, [AM-12], three table checks of `academy_session`, which tie
`finished_at`, `score_correct` and `withdrawn_count` to `status='finished'` as the earlier text
ties `score_denominator`. None of it locks a further existing table: the migration holds
`ShareRowExclusiveLock` on `attempts` and `"user"`, which its foreign keys and its trigger need
anyway. Measured with the gate 0.3 draft, which carries AM-1 and AM-2, and again with the SQL
above over stub tables, where the locks on the two existing tables are the same with and without
AM-14. T10 runs on the shipping migration.

Score at finish is stored once: denominator = items not withdrawn at that moment; answered
items always count. Results never recompute it. [AM-12] The statement that sets
`status='finished'` writes `score_correct`, `score_denominator`, `withdrawn_count` and
`finished_at`, whatever the reason. [AM-9] For an expiry that statement belongs to the write that
persists it, however long after `expires_at` ("Implementation clarifications", line 23).

## Web write transaction (submit)

1. Before it: input validation. 2. `BEGIN; SET LOCAL statement_timeout='2s'; SET LOCAL
lock_timeout='1s';`
3. `pg_try_advisory_xact_lock(<learning class>, hashtext(user_id))`; not taken: `session_busy`.
4. `SELECT 1 FROM "user" WHERE id=$1 FOR KEY SHARE`. [AM-9] No row: "Implementation
clarifications", line 16.
5. Session `FOR UPDATE` with `user_id` predicate, then items.
6. Replay: equal `action_key` and `action_hash` returns that item's projection and the current
   snapshot, `replayed:true`; a different hash is `idempotency_conflict`. `action_hash` =
   SHA-256 of canonical JSON `{sessionId, expectedSessionVersion, questionId, questionRevision,
   action, optionId|null}` (key and receipt excluded). [AM-9] The key is looked up among the
   items of the named session only ("Implementation clarifications", line 3; "Open for the
   owner", item 12; pending).
7. Finished or expired; version; `questionId` is current; item unchanged; option id. [AM-9] The
   two item checks are one decision with three codes ("Implementation clarifications", line 4).
8. Insert the attempt (`attempted_at=clock_timestamp()`, domain and correctness from the
   bank), update item and session, `COMMIT`.

No path holds one pool connection while asking for another. `40P01`/`40001` retry once; `55P03`
and `57014` map to `temporarily_unavailable` ([AM-9]: so do the other failures of "Implementation
clarifications", line 22). The lock order an MCP write would need is under "Tracked by #746".

Start runs steps 2-4 (waiting, not trying, is acceptable for clear history only; [AM-4] the
clear takes both locks, see "Erasure"). [AM-9] A start that asks for a mode this release does not
implement is refused before that ("Implementation clarifications", line 12). A repeated
`start_key` with equal hash returns its recorded session (current snapshot, same `resumed`); unequal
hash is `idempotency_conflict`; this holds for resumed starts too (`start_hash` = SHA-256 of
canonical `{courseId, mode, filter, size, domainId|null, replace|null}`, defaults filled in). If the
session was erased or purged the receipt is gone and the start is new ([AM-13]: which session
rows a start locks, "Implementation clarifications", line 21). Otherwise: return the active
session, or check quota, read latest attempts on the same client (`db.mjs:322-330`), order unseen
first, shuffled. Replace is web only and requires `replace:{sessionId, expectedSessionVersion}`.
[AM-9] What each filter selects: "Implementation clarifications", line 18. What a start takes and
the order of its checks: line 19.

[AM-3] Start on an expired session. A session that nobody wrote to after `expires_at` is still
stored `active`. When a start of an implemented mode whose key has no receipt ([AM-9]) finds such
a row for the learner, course and mode, which it has locked ([AM-13], "Implementation
clarifications", line 21), it first persists it as `finished(expired)` and stores its
score, as any write does ("State machine"), and then goes on as if no active session existed: quota
check and creation. Both happen in the one start transaction. The expired session is never
returned as the active one, no `replace` is needed, and the stored `active` row cannot block the
new session through `academy_session_one_active`. [AM-9] A start that is refused after the expiry
was stored, and a `replace` that names the expired session: "Implementation clarifications",
line 13.

Caps per learner per UTC day, per channel: web 40 new sessions and 1,000 new items (D12); MCP 20
and 200 (D7), exercised only once an MCP start exists; beyond them `daily_limit_reached`. Size
defaults to 10, maximum 50, filter `remaining` (D7). Disconnecting an app keeps sessions (D10).
Clearing history does not reset them. They slow extraction and do not prevent it: over days an
account can be shown the whole bank, which is already public in the web bundle.

Resumed starts keep at most 20 receipts per session: recording another deletes the oldest resumed
one, so an older resumed key is treated as new. The creating receipt is never dropped.
[AM-1] "Oldest" is by `(created_at, start_key)` ("Data model").

Each start also purges, with `FOR UPDATE SKIP LOCKED`, up to 20 sessions of **any** learner that
finished or expired more than 90 days ago, except unfinished `mock_exam` rows (their retention is
A7's), and quota rows older than 2 days. No cron; so there is
no guaranteed deletion deadline when nobody starts sessions, and PRIVACY.md must say so.
[AM-9] Which starts purge, when, the exact predicate and the bounds of one purge:
"Implementation clarifications", line 6; [AM-13] the order of its locks, which the account
deletion needs, is there too.

Latency and capacity are **unmeasured**: roughly ten statements per submit on one app
connection (pool 6; role limit 30 unchanged). T14 measures.

## Required before PR1 merges (for A7 rollback)

No A4 release creates a mock row, but a rollback from A7 can meet one. `service.mjs` checks the
stored mode after the ownership check: get (by id or course), submit, finish and results answer
`mode_not_available` with no snapshot, no item and no write, and never apply practice projections.
The purge skips unfinished `mock_exam` rows. Clear history and account deletion still delete them.
Both are tested (T1; [AM-9]: that clear history and account deletion remove such a row is asserted
by T9) and the PR1 release is the floor for any later mock rows.
[AM-5] With `mode` on `get`, "by course" is the lookup that names `mode` `mock_exam`: it is
refused with the same code whether or not a mock row exists. A lookup by course without `mode`
is a practice lookup, so it neither selects nor discloses a mock row. [AM-9] A `replace` that
names a mock row meets the same stored-mode check, leaves that row unchanged and replaces no
session ("Implementation clarifications", lines 12 and 13). A start that itself asks for such a
mode is refused with the same code before any receipt or session is read (line 12).
[AM-8] With PR1 delivered in slices, this is met only once the slice with finish, results and
purge and the slice with the new clear are both merged, and R1 is not cut before that
(`tasks.md`, "Delivery in slices"). A release cut inside the release window under an owner
exception is not the PR1 release and never the floor.

## Content change: what replay and results may show

| Item state | Unchanged | Changed or gone |
| --- | --- | --- |
| answered | stem, options, selection, outcome, key, explanations, sources, `attemptedAt` | `{position, questionId, selectedOptionId, correct, attemptedAt, contentChanged:true}` |
| skipped | `{position, questionId, status:"skipped"}` | same plus `contentChanged:true` |
| pending, any session state | `{position, questionId, status:"unanswered"}` | `{position, questionId, status:"withdrawn", contentChanged:true}` |

This applies to replay feedback and to results of active, finished and expired sessions. Only
`currentItem` of an active session carries text of an unanswered item. Past attempts stay.
A changed current item yields `question_unavailable` ([AM-9]: for a submit that names it, see
"Implementation clarifications", line 4); reads offer the next one and persist
nothing. Feedback carries all four explanations after the first answer (D8; [AM-5]: asserted
by T2).

[AM-9] A pending or skipped item whose key alone differs from the stored one is reported exactly
as any other change of that item: the current item, `question_unavailable`, `blocked`, the counts
and the stored score follow as for any change, and nothing differs with which option is or was
correct. This is the one dependency on the key before an answer. It is the recommended option of
"Open for the owner", item 7, pending the owner's approval of the digest.

## Session operations and conflict contract

Operations of the domain: start (with replace on the web), get, submit (answer or skip), finish,
results. `get` takes exactly one of `sessionId` or `courseId` ([AM-5]: and an optional `mode`,
default `practice`, which selects the session when looking up by `courseId`, there being one
active session per learner, course and mode; a requested `mock_exam` answers
`mode_not_available` until A7, whether or not such a session exists; `mode` belongs to the
lookup by `courseId` only: with `sessionId` the session is selected by its id and its stored
mode decides, and a `mode` sent together with `sessionId` is `invalid_input`, like sending both
ids). `snapshot` = `{sessionId, mode,
courseId, domainId, filter, status, finishedReason?, blocked?, sessionVersion, expiresAt,
counts:{total,answered,correct,skipped,withdrawn,remaining}, currentItem: null | {position,
questionId, questionRevision, domainTitle, stem, options:[{id,text}]}}`. Submit takes
`{sessionId, expectedSessionVersion, questionId, questionRevision, action, optionId?,
idempotencyKey}` and returns `{feedback, snapshot, replayed}` (feedback per the table, with the
server `attemptedAt` serialized as `server/routes/attempts.mjs` serializes it; null for a skip).
[AM-9] That "null for a skip" is read as: a skip has no attempt and so no `attemptedAt`. The
feedback of a skip, first response and replay alike, is the skipped row of the table,
`{position, questionId, status:"skipped"}`, plus `contentChanged:true` once the item has changed,
and it carries no `attemptedAt` key; neither does a skipped item of results. Every feedback and
every item of results carries `position` and `questionId`.
Results returns `{summary, items[], nextCursor}`. [AM-9] The other success bodies: start returns
`{snapshot, resumed}`, where `resumed` is false when its key created the session and true when it
returned an existing one, and a replay returns the recorded `resumed` with the current snapshot;
`get` returns `{snapshot}`; finish returns `{snapshot}` of the finished session, whose score is
read from results. No resume operation: start returns the active
session, get finds it by course. [AM-9] `summary`, the counts and what `get` and results answer:
"Implementation clarifications", line 20; paging: line 15; one state per read: line 21.

Errors are typed codes. With a snapshot: `version_conflict`, `stale_item`,
`question_unavailable`, `session_finished`, `item_already_answered`. Without: `not_found`,
`invalid_input`, `unknown_option`, `mode_not_available`, `no_eligible_questions`,
`daily_limit_reached`, `idempotency_conflict`, `session_busy`, `temporarily_unavailable`.

**A6 contract:** a snapshot is built only after the ownership check by the serializer of `get`.
A conflict writes nothing of the refused action ([AM-9]: a due expiry is still stored,
"Implementation clarifications", lines 3, 5 and 13, and the purge of a start, line 6, is no part
of the action); the client replaces its state, says the session moved and waits for a new choice;
it never resends. Web answers 409 with the same body. An unreadable store is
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

New `deleteUserAttempts`: take the learner advisory lock (waiting, 5 s), [AM-4] then the user
row lock of step 4 (`SELECT 1 FROM "user" WHERE id=$1 FOR KEY SHARE`; no row means the account is
gone and nothing is deleted), delete sessions
(receipts and items cascade) and attempts in one transaction, [AM-13] in that order, the
sessions first. Account deletion cascades. Revocation on the MCP surface is #746.

[AM-13] Why the order is binding: a purge holds sessions without the learner lock. A clear that
deletes the attempts first reaches the items through `attempt_id` while the purge holds their
session, and its trigger then waits for that session. Measured on PostgreSQL 16.16 and 17.12 with
the purge of line 6 holding its rows: with the attempts deleted first, `40P01` on the clear in 3
of 3 held runs on each; with the sessions first, no error in 9 held runs on each. Which side fails
with the attempts first depends on when the purge goes on. Measured again on both versions, 3 held
runs at each of 0, 0.6, 1.3, 1.7 and 3 s after the clear began to wait: up to 0.6 s, `40P01` on
the clear; from 1.3 s, `55P03` on the purge under its own lock timeout, an error that a start
swallows (line 6); with the sessions first, no error in any. The cycle needs an item of the held
session that references one of the learner's attempts: without one, attempts first showed no
error.

[AM-4] These are the locks of steps 3 and 4 of the web write transaction, in the same order, waiting
instead of trying, which that section already allows for clear history. The clear sets
`lock_timeout='5s'` and no statement timeout of its own, so a large history is deleted as today.
[AM-9] `lock_timeout` bounds each lock wait of that transaction separately, those of the deletes
included (line 14). Why the row lock is needed: without it, a clear that has deleted the sessions
and an account deletion whose cascade has reached `attempts` wait for each other. Measured on
PostgreSQL 16 and 17 with that interleaving held (the account deletion starts between the two
deletes of the clear): a deadlock, `40P01` after `deadlock_timeout`, in 10 of 10 runs; the
victim was the account deletion in 9 and the clear in 1. With the row lock: no deadlock in 10
runs, both statements succeed, and with the account deletion first the clear waits for it, finds
no user row and deletes nothing. The deadlock without the lock depends on the order of the
cascades, which was read on a local database and not in production; the result with the lock
does not, because the account deletion then waits on the user row before any cascade.
[AM-13] With the clear's delete order, measured on PostgreSQL 16.16 and 17.12 with the SQL above
over stub tables, in all six relative orders of the cascades to `attempts`, to the sessions and to
the receipts, 3 held runs each: without the row lock, `40P01` in every run of the two orders that
fire the cascade to `attempts` first of the three, and no error in the other four; with the lock,
no error in any. The victim was the account deletion when the clear went on at once, and the
clear when it went on 1.5 or 3 s later (3 runs each, one of the two orders). In the stub schema
as first created the cascade to `attempts` fired first.
[AM-9] What the clear answers, on a lock timeout and when the account is gone, and why it is
not retried: "Implementation clarifications", line 14.

The trigger is a partial backstop for old images only. An old image's clear removes sessions
only if it deleted at least one attempt: sessions with an answer are always covered, but sessions
with only skipped or unanswered items survive (no answers, until purge or account deletion;
[AM-11], measured: such a session survives only when that clear deleted no attempt of the
learner, and when it deleted at least one, all the learner's sessions go, finished and skip-only
ones included; quota rows survive an old image's clear, as they survive the new one). With
old and new pods mixed, an old pod's clear can miss an attempt a new pod is committing, as two web
writes can today. Hence ordering: `ACADEMY_SESSIONS` stays off until every pod runs the release
with the new clear; on rollback turn it off, wait for all pods, then roll the image. [AM-11] The
same order keeps the purge away from an old pod's clear: with sessions present the two can
deadlock, and the purge's user row step ([AM-13]) does not prevent it, because the old clear
takes no user row (forced locally on PostgreSQL 17 with the draft migration: 3 of 3 held runs
without a user row lock in the purge and 3 of 3 with it).

## Threat model

MCP-only rows are under "Tracked by #746".

| Threat | Control | Residual |
| --- | --- | --- |
| IDOR, guessing | identity from web session; uniform `not_found` | none known |
| Key leak before answer | keyless revision; one projection; metamorphic test | keys public elsewhere; [AM-9] an item stored under another key reads as changed, never which way ("Content change") |
| Replay, reorder, stale client | key and canonical hash, version, item identity | none known |
| Erase race | learner lock; user row lock ([AM-4]), taken by the purge too; the clear's delete order ([AM-13]); cascades; ordering | old-image cases above |
| Withdrawn or changed content | eligibility, two revisions, projection table | pod skew during rollout |
| Extraction, flooding | daily caps, page limit, rate limits, try-lock | whole bank over days |
| Log leakage | method, path, status, code only | none known |
| CSRF | same-origin check, SameSite | as today |

## Rate limit, clarifications and open points (amendment of 2026-12-05)

### Rate limit of `/api/practice-sessions` [AM-6]

`tasks.md` task 5 requires a rate limit and the earlier text gave no number. The five routes,
counted together, are limited to 600 requests a minute per client address and to 60 a minute per
signed-in learner; over either limit the answer is 429. These are the two numbers `/mcp/me` uses
today (`requirements.md`, evidence), applied as new limits on new routes: no existing limit
changes. The repository's default limiter (10 requests per 10 minutes per address) is not used,
because one session of 10 items already needs 11 requests. The owner approves both values
together with the digest of this text ("Open for the owner"); until then they are proposed.

The address limit is a flood bound shared by everyone behind one address, as on `/mcp/me`: more
than ten learners at the per-learner maximum behind one address exceed it (15 of them make 900
requests a minute), so learners who share an address can meet it before any of them reaches 60.
T11 asserts both limits. T14 keeps the limiter in the measured path, configured so that it
cannot reject, and counts no refused request as a sample (`tasks.md`).

### Implementation clarifications [AM-9]

Each line fixes one reading of text that is already in this proposal, so that it can be built
exactly. None is meant as a new decision; what would be one is under "Open for the owner". Where
the earlier text leaves a choice to be made (lines 2, 3, 9, 17, 18 and 23, and the one dependency
on the key under "Content change"), the text states the recommended option of items 7 to 13 there,
pending the owner's approval of the digest.

1. **HTTP status per typed error.** The typed code is the contract ("Errors are typed codes").
   The web adapter sends it as `{"error":"<code>"}`, with `snapshot` where the contract gives
   one, and derives the status from the code: 409 for the five codes that carry a snapshot ("Web
   answers 409 with the same body") and for `idempotency_conflict`, `session_busy`,
   `mode_not_available` and `no_eligible_questions`; 404 for `not_found`; 400 for
   `invalid_input` and `unknown_option`; 429 for `daily_limit_reached`; 503 for
   `temporarily_unavailable`. A missing web session answers 401 and a cross-origin write 403, as
   `/api/attempts` does. A client tells typed errors apart by the code, not by the status.
   Each of the five successes answers 200 ("Session operations and conflict contract"). A
   request passes, in this order: the limit per client address, which counts every request on the
   five routes; the same-origin check of a write; the web session; the limit per learner; input
   validation. Over either limit the answer is the 429 of the repository's limiter,
   `{"error":"Too many requests. Please try again later."}`, which is no typed code, unlike 429
   `daily_limit_reached`; 401 and 403 keep the bodies of `/api/attempts`
   (`requirements.md`, evidence). A request body over 8 KiB, the bound of `/mcp/me`, is
   `invalid_input`, and every response of the five routes carries `Cache-Control: no-store`.
2. **No session id in a path.** The five operations are five fixed paths:
   `POST /api/practice-sessions/start`, `GET /api/practice-sessions/session` (`get`),
   `POST /api/practice-sessions/submit`, `POST /api/practice-sessions/finish` and
   `GET /api/practice-sessions/results`. A session id travels in the JSON body of a write or in
   the query string of a read, never in the path: the error log keeps method, path, status and
   code and drops the query string ("Log leakage" row; `requirements.md`, evidence).
   Recommended option of "Open for the owner", item 9; pending.
3. **Order of checks in submit.** Steps 1 to 7 are an order, and the first check that fails
   decides the answer: input (`invalid_input`), learner lock (`session_busy`), ownership
   (`not_found`; also when step 4 finds no user row, line 16), stored mode
   (`mode_not_available`), replay by `action_key` (the recorded result, or
   `idempotency_conflict`), finished or expired (`session_finished`; for an expired session this
   request is the "next write" that persists `finished(expired)`, and nothing of the submitted
   action is written), version (`version_conflict`), the item that `questionId` names (line 4:
   `item_already_answered`, `question_unavailable` or `stale_item`), option id
   (`unknown_option`). Replay comes before every state check, so a repeated key still gets its
   recorded result after the session advanced or finished (T3). A submit key counts within its
   session: it is looked up among the items of the session that the submit names, as
   `UNIQUE (session_id, action_key)` has it, so a key already used on another session, one that
   a `replace` ended included, is a new submit on this one (recommended option of "Open for the
   owner", item 12; pending). Input validation judges shape only: `sessionId` and
   `idempotencyKey` are UUIDs, `expectedSessionVersion` is an integer, `questionId` and
   `questionRevision` are non-empty strings, `action` is `answer` or `skip`; with `answer`,
   `optionId` is a non-empty string, and with `skip` it is absent or null, which are one payload
   (`action_hash` writes `optionId|null`). A violation is
   `invalid_input`. Whether an `optionId` is one of the item's options is the last check alone,
   so an unknown one sent for an item that is not the current one gets that item's code
   (line 4).
4. **The item checks: `item_already_answered`, `question_unavailable`, `stale_item`.** Step 7
   lists "`questionId` is current; item unchanged". The current item is defined over this pod's
   bundle ("State machine"), so an item that is current is unchanged here by definition, and
   the second check could never fail after the first. The two are therefore one decision, made
   once the version has matched, on what `questionId` names. Every outcome below carries the
   snapshot and writes nothing:
   - an item of this session that already has an answer: `item_already_answered`;
   - a pending item of this session that is changed or gone in this pod's bundle:
     `question_unavailable`. This is the case "Content change" names ("A changed current item
     yields `question_unavailable`"): the client was shown the item by a pod on another bundle.
     In the snapshot the current item is the next available one, or null with `blocked`;
   - anything else that is not the current item: `stale_item`. That is a skipped item, a
     pending item that is unchanged but not the lowest available one, and a question that is
     not an item of this session;
   - the current item, sent with a `questionRevision` other than the stored one: `stale_item`,
     because the card the client holds is not the one this session stores.
5. **Finish: order of checks and reason.** Finish takes the session id and the expected version
   and no reason. The first check that fails decides: input (`invalid_input`), learner lock
   (`session_busy`), ownership (`not_found`; line 16), stored mode (`mode_not_available`),
   finished or expired (`session_finished` with the snapshot; for an expired session this
   request persists `finished(expired)`, as a refused submit does), version (`version_conflict`
   with the snapshot). The server records `content_unavailable` when the session is blocked
   (items pending, none available) and `ended_by_learner` otherwise. No client input can produce
   `completed`, `replaced` or `expired`.
6. **Purge.** Every start that passes input validation runs the purge, whether it is accepted,
   refused or answered from its receipt as a replay (D9, "at any start"); input validation of a
   start judges shape only (line 19), so a refusal for its mode, its size or an unknown course or
   domain does not keep it from purging. A request refused for its address or learner limit, its
   origin, its web session, the size of its body (line 1) or its shape is not a start and does not
   purge. The purge is maintenance apart from the start, opportunistic (D9), and must never fail
   a start or change its answer: it runs once the start's own transaction, if one was opened, has
   ended, committed or rolled back, in its own short transaction, and its errors are logged and
   swallowed. It is no part of what the rules for a replayed or a refused start, lines 12, 13 and
   16 among them, call writing or storing nothing: those speak of the start's own transaction.
   The purge of a replayed start leaves out the session that the start replayed, so a replay
   writes nothing to that session; once that session is purgeable, a later start removes it.
   Purgeable are a session finished for a reason other than `expired` whose `finished_at` is more
   than 90 days old, and a session stored `finished(expired)` or still stored `active` whose
   `expires_at` is more than 90 days old; never an unfinished `mock_exam` row. [AM-9] The two do
   not overlap: `expires_at` alone never makes purgeable a session finished for another reason,
   also when its `finished_at` is later than its `expires_at`, which a `replace` or a finish that
   passed the expiry check just before the deadline can leave. [AM-12]
   Every transition to `finished`, whatever the reason, writes `finished_at` in the same
   statement. Quota rows are purgeable when `day` is more than two UTC days old. The quota delete
   picks its rows with `FOR UPDATE SKIP LOCKED` too: without it the purge and an account deletion
   that meet two stale quota rows of one learner in opposite order can deadlock (forced locally
   on PostgreSQL 17 with the draft migration: 3 of 3 runs, none of 3 with the skip). A practice
   session finished for a reason other than `expired` has an `expires_at` no later than its
   `finished_at` plus 30 days (line 8). A writer of another mode keeps that bound (the fixed
   mock deadline in A7's proposal does) or removes the following condition in its own proposal.
   So every purgeable session also has an `expires_at` more than 60 days old, and the query adds
   that as a redundant condition, which lets `academy_session_expiry` serve both branches
   without changing which rows are purgeable; [AM-14] `academy_session_quota_day` serves the
   selection of the quota rows. [AM-9] Measured on PostgreSQL 16.16 and 17.12 over stub tables: a
   seeded row `finished(replaced)` with `expires_at` 91 and `finished_at` 89 days old is selected
   when the second kind is not limited to its two states and not selected with the predicate
   above, and the reading of the owners with that predicate and the redundant condition uses
   `academy_session_expiry` on 100,000 sessions.
   [AM-13] Order of the purge's locks. The purge locks no session before it holds the `"user"`
   row of that session's owner. In its transaction it (i) reads the owners of at most 20
   purgeable sessions, taking no lock; (ii) in a statement of its own takes `FOR KEY SHARE SKIP
   LOCKED` on those `"user"` rows; (iii) selects at most 20 purgeable sessions of the owners that
   it now holds, under the same predicate, `FOR UPDATE SKIP LOCKED`, and deletes them by id. The
   sessions of a learner whose `"user"` row is held for deletion are left to a later purge. The
   quota rows are not tied to that row: the quota delete skips those that the deletion has locked
   and may remove a stale one that its cascade has not reached; the deletion then waits for the
   purge to end, and the purge waits for nothing of the deletion (measured on PostgreSQL 16.16
   and 17.12 over stub tables, in all 24 cascade orders, with the deletion held before each of its
   four cascades from `"user"` while a whole purge ran, and started while an open purge held the
   quota row that it had removed: no error and no row of the learner left). Why the owner rows
   come first: an account
   deletion removes the `"user"` row and then runs the cascades of the tables that reference it
   in the order of their trigger names; those names carry object ids, so the order is whatever a
   migration or a restore happens to give and is no invariant. When the cascade to the receipts
   runs before the cascade to the sessions, a purge that has locked a session waits, in its own
   cascade to the receipts, for a receipt that the deletion has removed, while the deletion waits
   for that session. Measured on PostgreSQL 16.16 and 17.12 over stub tables with the SQL above,
   the four cascades from `"user"` forced into each of their 24 orders, with the deletion held
   before each of five cascade statements and, in a sixth case, started while the purge held its
   rows. A purge that locks sessions first, run both with its lock timeout and without: in the
   12 orders with the sessions cascade first, no error in 72 runs of either kind; in the 12 with
   the receipts cascade first, 32 of 72 runs of either kind failed on each version, all 12 of the
   sixth case with `40P01` on the account deletion and the other 20 on the purge (`55P03` with
   its lock timeout, `40P01` without; in 3 of the former on PostgreSQL 17 on the deletion too).
   With the owner rows first: no error, and no row of the learner left, in all 288 runs on each
   version. [AM-14] The receipts that a purge's cascade reaches belong to the owners whose rows
   it holds.
   [AM-9] Bounds of one purge. Its transaction begins with `SET LOCAL statement_timeout='2s';
   SET LOCAL lock_timeout='1s'`, the values of step 2, so that it does not run under the
   database defaults of 60 s and 10 s (`requirements.md`, evidence). It removes at most 20
   sessions and at most 500 quota rows, so that a backlog of quota rows is worked off over
   several starts instead of exceeding the statement timeout at every one. It takes its
   connection after the start has released its own and waits for one no longer than the pool's
   connection timeout. The response of the start, a refusal or a replay included, is sent after
   the purge has ended. A purge that fails, a timeout included, rolls back whole and leaves the
   rows to a later start.
   `SKIP LOCKED` covers the rows that the purge selects, not the item and receipt rows that its
   cascade removes; there the lock timeout is the bound.
7. **Quota rows and clear history.** "Clearing history does not reset them" means the clear
   deletes no `academy_session_quota` row. Those rows go with the account (foreign key) or
   with the purge.
8. **What moves `expires_at`.** In "`expires_at` = last write + 30 days" the writes are the
   creation of the session and each accepted answer or skip. A read, a replay, a resumed start
   and a refused request do not move it; finish and replace end the session. So the "30 idle
   days" of D9 are 30 days without an answer or a skip, reopening a session without answering
   does not extend it, and PRIVACY.md words it that way.
9. **Boot with the flag on.** "Fail closed" is the behaviour the catalogue has today under
   `ACADEMY_MCP`: with `ACADEMY_SESSIONS=on` the bank is loaded at boot and a missing or corrupt
   bundle or a manifest mismatch is fatal at boot. With the flag off nothing is loaded and no
   route is mounted. Recommended option of "Open for the owner", item 8; pending.
10. **MAC key.** "HKDF from `BETTER_AUTH_SECRET`" is HKDF-SHA-256 with the secret as input key
    material, an empty salt, the info string `mctl-academy/session/content-mac/v1` and a 32-byte
    output; `content_mac` is HMAC-SHA-256 under that key, stored as lowercase hex. Both
    revisions and the action and start hashes use one canonical form: JSON with sorted object
    keys and no insignificant whitespace, in UTF-8.
11. **Advisory lock class.** `<learning class>` is one constant for every session write and for
    the clear: 1755900000. It differs from the two classes in use today (1755400000, the OAuth
    pair lock; 1755500000, the ledger sweep lease; `requirements.md`, evidence), so the lock
    families cannot collide.
12. **Start: size, caps and `replace`.** A session has the number of items asked for, or all
    the eligible ones when there are fewer: size = min(requested, eligible), and none eligible
    is `no_eligible_questions` ("eligible" here means selected by the filter, line 18). A start
    whose session or items would pass a daily cap is refused with `daily_limit_reached`; a
    session is never shortened to fit. A replacing start creates a session, so it counts as a
    new session and its items as new items. The session
    that `replace` names is checked like any named session, in this order: unknown or not the
    learner's, `not_found`; a stored mode this release does not implement,
    `mode_not_available` ("Required before PR1 merges"); of another course than the start
    names, `invalid_input`; finished, `session_finished` with its snapshot; another version,
    `version_conflict` with its snapshot. A start whose `replace` is refused creates no session
    and marks none `replaced`. The same holds when the `replace` checks pass and the start is
    then refused for an unknown course or domain (line 19), with `daily_limit_reached` or with
    `no_eligible_questions`: the named session stays active at its version and nothing is
    written. A session is marked `replaced` only in the transaction that creates its
    successor. A start that itself asks for a mode this
    release does not implement is refused with `mode_not_available` right after input
    validation, before any receipt or session is read and so before line 13 applies: it returns
    no snapshot and stores nothing, an expiry included, also under a key that has a receipt.
    "Written" and "stores nothing" here, and in lines 13 and 16, speak of the start's own
    transaction; its purge is line 6.
13. **Start on an expired session, refused or with `replace`.** [AM-3] holds for every start of
    an implemented mode whose key has no receipt, so neither for a replay nor for an
    `idempotency_conflict`, unless the start is refused before it reads the session (below). The
    expiry is stored when the start meets the expired row, before `replace`, the course and
    domain, the caps and the selection are checked. If one of them then refuses the start (a
    `replace` error of line 12, an unknown course or domain, `daily_limit_reached`,
    `no_eligible_questions`), the transaction commits the expiry and creates nothing, as a
    refused submit does (line 3). "One transaction" means that no new session is created without
    the expiry stored, not that the expiry waits for a new session. A `replace` that names the
    expired session names a finished one and gets `session_finished` with its snapshot; the next
    start without `replace` creates the new session. A start refused before it reads the session
    (input validation, `mode_not_available` for its own mode, a size out of bounds,
    `session_busy`, no user row, `idempotency_conflict`), or one whose transaction aborts
    (`temporarily_unavailable`), stores nothing. A row whose expiry a start stored and that is
    already purgeable may be removed by the purge of that start, or of a later one (line 6).
14. **Clear history: responses.** Whenever the clear completes it answers as today,
    `{"success":true}`, also when it found no user row and deleted nothing. One refusal is new.
    `lock_timeout='5s'` bounds each lock wait of the clear's transaction separately, that for the
    learner lock, that for the user row and any wait of its deletes for a row lock, so a clear
    can take longer than 5 s in all. A `55P03` from any of them rolls the transaction back whole:
    the clear deletes nothing and answers 503 `temporarily_unavailable`; today's single statement
    sets no lock timeout of its own and runs under the database default of 10 s. The clear sets
    no statement timeout, so the database default of 60 s stays (`requirements.md`, evidence).
    The clear is not retried. The retry-once rule of the web write transaction is for session
    writes; with the user row lock the measured deadlock does not occur, and any other database
    error, `57014` and `40P01` included, fails the request with the 500 of today's error handler,
    so that a deadlock stays visible (the reverted control of T9 relies on it). Measured locally
    on PostgreSQL 16.16 and 17.12: two successive waits of 0.8 s under a lock timeout of 1 s both
    succeed, and a clear whose delete waits for a held attempt row fails with `55P03` after 5 s
    with nothing deleted.
15. **Results paging.** Item positions are numbered from 0 in the order of the session.
    `cursor` is an item position from 0 and `limit` is 1 to 10, the bounds of the read tool
    under "Tracked by #746", so that the web adapter and a later MCP adapter page alike. The
    cursor is inclusive: a page holds, in position order, up to `limit` items whose position is
    `cursor` or greater. `nextCursor` is the position of the first item after the page, and null
    when there is none; a cursor past the last position gives an empty page. An omitted `cursor`
    is 0 and an omitted `limit` is 10; a value outside the bounds is `invalid_input`. This is
    the "page limit" of the threat model.
16. **No user row at step 4.** A start, a submit or a finish whose step 4 finds no user row
    answers `not_found` and writes nothing: the account is gone. The clear: line 14.
17. **What raises `sessionVersion`.** The earlier text names answer and skip. Every stored
    change of a session raises it by one: an accepted answer or skip (once, also when it
    completes the session), a finish, a replace on the session it ends, and a stored expiry. A
    read, a replay, a resumed start and a request that stores nothing do not; a read that only
    reports an expiry shows the stored version. Recommended option of "Open for the owner",
    item 10; pending.
18. **Filters.** The candidates of a new session are the questions of the eligible bundle in the
    course and, if one is given, the domain. The latest attempt of the learner at a question is
    the one with the greatest `attempted_at`, then the greatest `id` (the rule of
    `server/db.mjs` and `shared/progress.mjs`). `all` selects every candidate; `remaining` those
    with no attempt or an incorrect latest one; `mistakes` those whose latest attempt is
    incorrect. Candidates with no attempt come first, then the others, each group shuffled.
    "Eligible" in line 12 means selected here, so a `mistakes` start of a learner none of whose
    latest attempts is incorrect is `no_eligible_questions`. These are the meanings of the web
    practice screen at the pin (`client/src/practice/usePracticeSession.ts:57-75`). Recommended
    option of "Open for the owner", item 11; pending.
19. **Start: input and order of checks.** The first check that fails decides, in this order:
    - input validation (`invalid_input`), which judges shape only: `idempotencyKey` is a UUID;
      `courseId` is a non-empty string; `mode`, if sent, is `practice` (the default) or
      `mock_exam`; `filter`, if sent, is `remaining` (the default), `mistakes` or `all`;
      `size`, if sent, is an integer (default 10); `domainId` is absent, null or a non-empty
      string; `replace` is absent, null or an object with a UUID `sessionId` and an integer
      `expectedSessionVersion`;
    - a mode this release does not implement (`mode_not_available`, line 12);
    - the learner lock (`session_busy`) and the user row (`not_found`, line 16);
    - the receipt of the key: the replay, or `idempotency_conflict`, so a key that has a receipt
      and comes with another payload, a `size` out of bounds included, is
      `idempotency_conflict`;
    - under a key with no receipt, a `size` below 1 or above 50 (`invalid_input`);
    - the active session of the learner, course and mode: if it is past `expires_at`, its expiry
      is stored (line 13);
    - with `replace`, the checks of line 12; without it, an active session is returned as it is,
      whatever filter, domain or in-bounds size this start names;
    - only when a session is to be created: a course that the course catalogue of the bank does
      not list, or a domain that it does not list for that course (`invalid_input`);
    - then the daily session cap (`daily_limit_reached`), the selection
      (`no_eligible_questions`, line 18; a listed course or domain with nothing to select ends
      here) and the daily item cap (`daily_limit_reached`).

    Of these refusals only input validation of shape keeps a start from purging (line 6). None of
    those made before the active session is read stores anything of a session (line 13). An active
    session of a course that the catalogue no longer lists is still returned.
20. **`get` and results: what they return.** Their input is judged by shape as in line 3
    (`sessionId` is a UUID, `courseId` a non-empty string; a `mode` sent with `courseId` is
    `practice` or `mock_exam`; for results also line 15). A `get` by `courseId` of a mode this
    release implements (`mock_exam` is refused first, "Session operations and conflict
    contract") selects the stored `active` session of the learner, course and mode. If there is
    none, whatever finished sessions exist and whether or not the course is listed, it answers
    `not_found`. A row stored
    `active` whose `expires_at` has passed is reported by `get` and by results, and in the
    snapshot of a replayed submit or start, with nothing written to it, as `status:"finished"`,
    `finishedReason:"expired"`, `currentItem:null`, without `blocked`, at its stored
    `sessionVersion` (line 17). For a lookup by `courseId`, `not_found` and a reported expiry
    mean the same: there is no session to go on with, and a start creates one. The recovery
    table of A6's proposal (issue-709), which maps `not_found` to a session that no longer
    exists and reads by course first, has to read these two answers so for that lookup; that is
    A6's text, which this amendment does not change. `counts`: `total` is the number of items;
    `answered`, `correct` and `skipped` come from the stored items; of the pending items,
    `withdrawn` counts those that are not available and `remaining` those that are. For a
    session stored `finished`, `withdrawn` is the stored `withdrawn_count` and `remaining` the
    other pending items, whatever the serving bundle holds by then; `items[]` still follows
    "Content change", so after a later change an item may read `withdrawn` that this count does
    not include. `summary` is the snapshot without `currentItem`, plus `finishedAt` and `score`.
    For a session stored `finished` they are its `finished_at` and `{correct: score_correct,
    denominator: score_denominator}`; otherwise, an expiry that is only reported included, both
    are null.
21. **One state per read.** The snapshot of `get`, and a page of results with its `summary`, are
    each read in one statement, or in one `REPEATABLE READ READ ONLY` transaction on one client,
    ownership check included. A write that commits meanwhile shows wholly or not at all, so no
    read shows an `active` session with no pending item and no `blocked`, or a page whose
    `summary` and `items` come from different states. A write reads the snapshot that it returns
    inside its own transaction, with that session's row locked `FOR UPDATE`. [AM-13] A start
    locks `FOR UPDATE`, with the `user_id` predicate, every session row that it judges or
    returns, before it looks at the row's status, expiry or version: the session of its key's
    receipt, the active session of the learner, course and mode, and the session that `replace`
    names. The purge skips a locked row, so it cannot remove one between the start's reading it
    and the start's writing or returning it. If the row is gone when the start comes to lock it,
    a purge removed it: the receipt of a replay went with it, so the start is new; an active
    session counts as none, so nothing is stored for it ([AM-3]) and the start goes on; and a
    session that `replace` names is `not_found`. Measured locally on PostgreSQL 16.16 and 17.12,
    a start meeting a stored-active row 91 days past `expires_at`, in 3 runs each: read without
    a lock, a purge removes the row before the expiry is stored; read `FOR UPDATE`, the purge
    passes it by, and a start that comes while the purge holds the row waits, within its lock
    timeout, and then finds no row (T5).
22. **Other failures of the five routes.** Besides `55P03` and `57014`, a wait for a pool
    connection that exceeds the pool's connection timeout, a `40P01` or `40001` that the one
    retry meets again, and a refused or lost database connection answer `temporarily_unavailable`.
    Any other error answers as today's error handler does.
23. **An expiry that is stored late.** An expiry is stored by the first start (line 13),
    submit (line 3) or finish (line 5) that comes to that check of a session past its
    `expires_at`, which can be long after. For the four values of [AM-12] the session finishes
    with that write: `finished_at` is the time of the write, not `expires_at`, and
    `score_correct`, `score_denominator` and `withdrawn_count` are those that the bundle of the
    pod serving it gives, so a pending item that has become unavailable by then counts as
    withdrawn although it was available at `expires_at`. Nothing stored says what a bundle held
    at an earlier time. `expires_at` stays as it is, and the purge counts from it (line 6). This
    is the rule for the practice sessions that A4 stores; how a mock is finalized is A7's.
    Recommended option of "Open for the owner", item 13; pending.

### Open for the owner

A GO on the digest of this amended text approves items 1 to 5. Items 7 to 13 are choices: the
text states option A of each, the recommendation, so the digest can be approved as it stands
only with the answer A to all seven, and another letter changes the text and needs a new digest.
Item 6 records an option that is not adopted and needs no answer.

**Approved by a GO on the digest**

1. [AM-1], [AM-2], [AM-12], [AM-14] The migration differs additively from the DDL of the earlier
   digest `sha256:5fd60543...5385`, on tables the migration creates: one column, three indexes
   (receipts by session, sessions by learner, quota rows by day), one unique constraint on
   `academy_session (id, user_id)`, one composite foreign key from the receipts to it, and three
   check constraints.
2. [AM-6], [AM-9] New limits on the five new routes: 600 requests a minute per client address
   and 60 a minute per signed-in learner, counted over the five together, where learners behind
   one address share the first; a request body of at most 8 KiB; `Cache-Control: no-store` on
   every response.
3. [AM-7], [AM-11] The two additions to the privacy disclosure and how they are published. The
   exact PRIVACY.md wording is shown to the owner before that change merges. The merge publishes
   it in the repository; the site's `/privacy` page shows it from the first release cut after the
   merge, R2 at the latest, and `ACADEMY_SESSIONS` stays off until the deployed page does. A
   rollback to an image from 0.1.130 on that is older than that release puts the previous policy
   back on the page (an earlier image has no such page and links to the file), while stored
   sessions remain and nothing purges them. [AM-9] The gate of task 6, before
   `ACADEMY_SESSIONS` is enabled "anywhere", is read as before it is enabled in any deployment of
   the service, previews included. A process that a test or the bench starts on a developer or CI
   machine, with a throwaway database and synthetic data only, is no deployment: the tests that
   are merge gates of the routes, T11 to T14, run with the flag on there.
4. [AM-9], [AM-5], [AM-13] Readings with a visible effect. The clarifications fix readings and
   are not meant as decisions, but these choose between readings that a learner or a client can
   observe, so they are named here:
   - line 1: the HTTP status of each typed error (the earlier text fixed only 409 for a
     conflict), 200 for each success, the order of the request checks, and the untyped 429, 401
     and 403 bodies;
   - line 3: the order of the submit checks, what is `invalid_input` (a `skip` that carries a
     non-null `optionId` included) and what is `unknown_option`, and that a submit to an expired
     session answers `session_finished`, stale version or not, and stores the expiry;
   - line 4: which of three codes a submit gets when it does not name the current item;
   - line 5: the order of the finish checks, so that a finish of an expired session answers
     `session_finished` and stores the expiry;
   - line 6: every start that passes shape validation purges, a replayed or refused one
     included, so the earlier "without a write" of a replayed start is read as speaking of the
     start itself and not of its purge, which leaves the replayed session out; a refused request
     that is no start does not purge. One purge runs under timeouts of 2 s and 1 s, removes at
     most 20 sessions and 500 quota rows, leaves the sessions of an account that is being deleted
     to a later one, and the response of the start waits for it; the two timeouts and the 500 are
     values approved with the digest;
   - line 8: a resumed start does not extend `expires_at`. A learner who reopens a session on
     day 29 and answers nothing loses it on day 31, and "30 idle days" in D9 and in PRIVACY.md
     means 30 days without an answer or a skip;
   - a blocked session still expires. The earlier text ends it "only on an explicit finish or
     replace"; this one reads that as "apart from expiry", as the state machine and D9 expire
     every idle session;
   - lines 12 to 15: the size of a session when fewer items are eligible, refusal instead of
     shortening at a daily cap, the errors of `replace`, a replacing start refused at a cap
     ending no session, a start that asks for `mock_exam` writing nothing of a session, a start
     on an expired session that is then refused, what clear history answers, with a 5 s bound on
     each of its lock waits and not on the whole of it, and results paging, with item positions
     from 0, an inclusive cursor and a null `nextCursor` at the end;
   - line 16: a start, a submit or a finish for an account that is already gone answers
     `not_found`;
   - line 19: the order of the start checks; a key reused with another payload is
     `idempotency_conflict` also when its `size` is out of bounds, unless a check before the
     receipt answers first, as it does with `mode` `mock_exam` (`mode_not_available`); a `size`
     outside 1 to 50 is refused, not clamped; an unknown course or domain is `invalid_input` only
     when a session would be created, so an active session is returned whatever filter, domain
     or in-bounds size the start names; the daily session cap is judged before the selection;
   - line 20: a `get` by course with no active session is `not_found`; a reported expiry has no
     score; what `summary` and the counts hold, and that a finished session keeps its stored
     withdrawn count although its items follow the serving bundle;
   - line 22: which other failures are `temporarily_unavailable`;
   - "Session operations and conflict contract": the success bodies of the five operations; a
     skip's feedback and its item of results carry no `attemptedAt`, which is how the earlier
     "null for a skip" is read; and `mode` on `get` belongs to the lookup by `courseId`, with
     `sessionId` it is `invalid_input`.
5. [AM-8] The release holds (`tasks.md`, "Delivery in slices"): from the merge of slice 1a until
   slices 1e and 1f are both merged no release of the repository is cut, content and fixes
   included, and a release inside that window is an owner decision, never the PR1 release or the
   floor for later mock rows. A release that contains slice 2a is the PR2 release, so none is cut
   from the merge of 2a until 2b and 2c are merged too.

**Not adopted, no answer needed**

6. Not adopted: purging only at a start that creates a session, which was considered while the
   work was planned so that a resumed start stays cheap. D9 says "at any start" and the text
   above says "Each start also purges", so line 6 has every start purge, replayed and refused
   ones included. Narrowing it would be a change to D9 and needs the owner.

**Choices that need an explicit answer**

7. [AM-9] "Content change" against the pre-answer rule. A stored pending or skipped item whose
   key alone differs in the serving bundle, after a content change or between two pods on
   different bundles during a rollout, is reported as changed before any answer, as "Content
   change" requires, while "Answers" in `requirements.md` says that nothing that is a function
   of the key is sent before the answer.
   - A (recommended): that report is the one allowed dependency, and it never says which option
     is or was correct. No behaviour changes.
   - B: judge an unanswered item by its public revision and eligibility only, and apply the
     keyed revision once it is answered. There is then no signal, but during a rollout a submit
     is graded by the key of whichever pod serves it, and the "Content change" criterion and T7
     change.
   - C: pin each session to its stored key or bundle. This needs new stored key data or new
     routing, conflicts with selecting and grading only from the eligible server bundle, and
     adds scope.

   Recommendation A: the report carries no option id, the keys are already public in the web
   bundle, and B trades the signal for grading that differs between pods.
8. [AM-9] A broken question bundle with `ACADEMY_SESSIONS=on` (line 9; the earlier text says
   "fail closed" and no more).
   - A (recommended): fatal at boot for the whole process, as the catalogue under `ACADEMY_MCP`
     is today.
   - B: boot, serve everything else and refuse only the session routes with
     `temporarily_unavailable`.

   Recommendation A: it is the shipped behaviour and a broken artefact shows at the rollout; B
   adds a degraded mode with tests of its own.
9. [AM-9] Where a session id travels (line 2; the earlier text fixes the
   `/api/practice-sessions` prefix).
   - A (recommended): five fixed paths, with the id in the body of a write or the query string
     of a read; line 2 names each with its method.
   - B: ids in paths, together with a change of the request log so that they are not written.

   Recommendation A: the request log stays unchanged.
10. [AM-9] What raises `sessionVersion` besides an answer and a skip (line 17; the earlier text
    names those two).
    - A (recommended): every stored change of a session, so a finish, a replace on the ended
      session and a stored expiry too. A read that only reports an expiry still shows the
      version from before it is stored.
    - B: only an answer and a skip. The end of a session shows in `status` alone, and the
      version is the same before and after an expiry is stored.

    Recommendation A: a client that compares versions sees that the session changed, and the
    finalization in A7's proposal already raises it.
11. [AM-9] What the filters select (line 18; the earlier text names `remaining`, `mistakes` and
    `all` and defines none of them).
    - A (recommended): the meanings of the web practice screen. `remaining` is no attempt or an
      incorrect latest one, `mistakes` an incorrect latest one, `all` every question.
    - B: `remaining` is only the questions with no attempt; the other two as in A.
    - C: `mistakes` is every question ever answered incorrectly, whatever the latest attempt;
      the other two as in A.

    Recommendation A: the web queue behaves so today, A6 moves the web `remaining` queue onto
    sessions (A6-D2), and a question answered correctly afterwards leaves `mistakes`.
12. [AM-9] How far a submit's idempotency key reaches (line 3). The earlier requirement says
    that the same key with another payload is `idempotency_conflict`; the DDL and step 6 of the
    earlier design look a submit key up within its session only.
    - A (recommended): within the session, as the DDL has it. A key reused on another session,
      the successor after a `replace` for example, is a new submit there, and the requirement
      says so.
    - B: across the learner's sessions: the reuse is `idempotency_conflict` for as long as the
      session that used the key exists. This adds a lookup over the learner's sessions to every
      submit.

    Recommendation A: it is what the earlier DDL enforces, and only a client that reuses a key
    meets the difference.
13. [AM-9] Which finish time an expiry that is stored late records (line 23; the earlier text
    says that the next write persists an expiry and that the score at finish is stored once, and
    names no finish time). In both options the score and the withdrawn count come from the
    bundle that serves that write, because nothing stored describes an earlier one.
    - A (recommended): `finished_at` is the time of the write that stores the expiry.
    - B: `finished_at` is `expires_at`, as A7's proposal takes the deadline for the instant of
      the finalization of a mock whose time ran out. Results then show a finish time earlier
      than the moment at which the score beside it was computed.

    Recommendation A: the finish time and the score describe one moment, as for every other
    finish, and the summary still shows when the session ran out, as `expiresAt`. The purge
    counts from `expires_at` in both.

## Rollout and GO/NO-GO

One flag, exactly `on` or off: `ACADEMY_SESSIONS` (domain, web routes). It is not enabled until
PRIVACY.md discloses server sessions, the 30 idle day expiry and the purge 90 days after finish or
expiry with no guaranteed deadline (D9), and the published text has been verified. [AM-9] That
gate speaks of deployments ("Open for the owner", item 3). Order: R1 migration, domain and new
clear, off; R2 web routes. Tables stay on rollback; `down` only by owner decision. Prove the old
image boots with the newer migration recorded.

[AM-7] The disclosure also names the per-day counter row and the stored selected option
(`requirements.md`, "Privacy disclosure (D9)"). [AM-8] PR1 and PR2 may each be delivered as
several small pull requests (`tasks.md`, "Delivery in slices"). R1 stays one release: none is cut
from the merge of the first PR1 slice that changes production behaviour (the migration) until
the slice with finish, results and purge and the slice with the clear-history transaction are
both merged, and "Required before PR1 merges" above is met only then. That window binds every
release of the repository; how it is held, why, and what a release inside it would need are in
`tasks.md`. The routes merge only with T11 to T14 passed, T14 on the head of the routes slice,
and no release that contains the routes is cut before the bench slice and the disclosure slice
are merged too: a release that contains slice 2a is R2, and none is cut from the merge of 2a
until 2b and 2c are merged.
[AM-10] The old image booting with the newer migration
recorded was shown locally, with a draft migration, on PostgreSQL 16.16 and 17.11 (`tasks.md`,
gate 0.3); T10 repeats it on the shipping migration.

[AM-11] Since release 0.1.130 the policy reaches readers in two steps (`requirements.md`,
evidence, the [AM-7] row): the merge publishes PRIVACY.md in the repository, and the site's
`/privacy` page changes only with a release that carries the module regenerated from it. So the
verification before the flag is turned on is of that page, as a release that carries slice 2c and
runs on every pod serves it. With the flag off no route is mounted, so no start runs and nothing
purges. A rollback to an image from 0.1.130 on that is older than the first release that carries
2c puts the previous policy, which does not name stored sessions, back on `/privacy` while the
stored rows remain; PRIVACY.md in the repository, which an earlier image links to, keeps the new
text.

- GO now: independent re-review of this amended proposal.
- NO-GO implementation (PR1, PR2) until that review is resolved and the owner approves a fresh
  content digest. The earlier conditions "A2 done" (#705 closed) and "D6-D10, D12, D13 decided"
  are met. [AM-10] The owner GO recorded on mctl-academy#707 on 2026-12-05 was bound to digest
  `sha256:5fd6054355e1907539a21c27d66eef2ea4b747a5ca172c7be579123963955385`, the text before the
  amendment of that day, and does not carry over to the amended text.
- NO-GO any MCP session tool, scope, step-up or activation: not A4 (#746).
- Stop and roll back on any isolation violation, pre-answer key leak or unintended change to
  `/mcp`, `/mcp/me` or existing grants. [AM-9] Under option A of "Open for the owner", item 7,
  the report of an item whose key alone differs as a changed item is not such a leak.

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
