# Design: issue-707-academy-a4-session-runtime

Pinned: mctl-academy `b52500b15219a04affd188068d96b7eefc46e7fb`. Evidence rows are in
`requirements.md`. Nothing here is implemented or tested; SQL and schemas are proposals.

## Shape

One module in the existing Hono monolith, `server/academy/session/`: `question-bank.mjs` (loads
`server/generated/eligible-bundle.json` with the manifest hash check of `catalog.mjs`, fail
closed), `policy.mjs` (per mode), `store.mjs` (SQL, app pool), `service.mjs` (the only writer).
Two thin adapters: MCP tools on `/mcp/me`, and `/api/practice-sessions` for the web (cookie
session, `requireSameOrigin` on writes). Neither adapter holds rules. `/api/attempts`, guest
practice and `/mcp` are unchanged.

Rejected: a separate service (no evidence), client-synced session blobs (no authority), event
sourcing on `attempts` (alters an immutable log).

## State machine

```
(none) --start--> active --submit/skip (version+1)--> active
active --last item resolved--> finished(completed)
active --finish--> finished(ended_by_learner)
active --start with replaceActive--> finished(replaced)
active --expires_at passed--> finished(expired)     finished is terminal
item: pending --answer--> answered | pending --skip--> skipped
      pending --(derived, not stored)--> withdrawn
```

The current item is derived: the lowest position that is pending and eligible in this pod's
bundle. Practice policy: immediate feedback, one answer per item, `expires_at` = last write + 30
days, evaluated lazily (a read reports `expired`; the next write or start persists it).
`mock_exam` is reserved: the same tables allow a selected option without an attempt (answers
revised until finish) and require `expires_at`; A7 adds feedback-at-finish and finalization on
access.

## Data model (one additive migration)

```sql
CREATE TABLE academy_session (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  mode text NOT NULL CHECK (mode IN ('practice','mock_exam')),
  course_id varchar(64) NOT NULL,
  filter text NOT NULL CHECK (filter IN ('remaining','mistakes','all')),
  status text NOT NULL CHECK (status IN ('active','finished')),
  finished_reason text CHECK (finished_reason IN
    ('completed','ended_by_learner','replaced','expired')),
  version integer NOT NULL DEFAULT 1,
  bank_version char(64) NOT NULL,           -- manifest sha256 of the bundle
  start_key uuid NOT NULL, start_hash char(64) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL, finished_at timestamptz,
  CHECK ((status='finished') = (finished_reason IS NOT NULL)),
  UNIQUE (user_id, start_key));
CREATE UNIQUE INDEX academy_session_one_active
  ON academy_session (user_id, course_id, mode) WHERE status='active';

CREATE TABLE academy_session_item (
  session_id uuid NOT NULL REFERENCES academy_session(id) ON DELETE CASCADE,
  position smallint NOT NULL,
  question_id varchar(255) NOT NULL,
  question_revision char(64) NOT NULL,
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
```

Plus a statement-level `AFTER DELETE ON attempts ... REFERENCING OLD TABLE` trigger that deletes
the sessions of the affected learners. It is a backstop: the new `deleteUserAttempts` deletes
sessions explicitly (a session with only skips has no attempt row), and the trigger keeps
erasure complete if the image is rolled back. No column of `attempts` changes. `SET LOCAL
lock_timeout='5s'` (the FK and trigger lock `attempts` briefly). No grant to `academy_readonly`.
`down` drops trigger, function and both tables.

`question_revision` = SHA-256 of canonical JSON of `{id, course_id, domain, stem,
options:[{id,text,correct}]}` sorted by option id. Explanation or source edits do not change it;
a change of meaning or key does.

## Write transaction (submit)

1. Before the transaction: schema, scope, proof MAC.
2. `BEGIN; SET LOCAL statement_timeout='2s'; lock_timeout='1s'`.
3. `pg_try_advisory_xact_lock(<academy_learning>, hashtext(user_id))`; if not taken,
   `session_busy` (retryable). Trying, not waiting, so one learner's burst cannot park the six
   app connections.
4. MCP only: `academy_oauth_lock_consent(user, client, needed_scopes)`; P0001 becomes 401
   `invalid_token`. Web: `SELECT 1 FROM "user" ... FOR KEY SHARE`.
5. `SELECT ... FROM academy_session WHERE id=$1 AND user_id=$2 FOR UPDATE`.
6. Items. Replay check: `action_key` found with equal hash returns that item's feedback and the
   current snapshot, `replayed:true`; unequal hash is `idempotency_conflict`.
7. Then: finished or expired; version; `questionId` equals the current item; revision and
   eligibility; option id; proof expiry.
8. `INSERT INTO attempts (..., attempted_at) VALUES (..., clock_timestamp())` with domain and
   correctness from the bank; update item and session; `COMMIT`.

Lock order is learner advisory, user, client, consent, session, rows, matching the OAuth order
of migration 1755300000000. Account deletion takes `"user"` first and cascades; clear history
takes the advisory lock (blocking, 5 s) and then deletes. On 40P01/40001 the whole transaction
is retried once with `withConflictRetry`; the idempotency check makes that safe. No code path
takes a second pool connection while holding one. Start runs the same steps 2-4, reads latest
attempts for the course scope on the same client (the statement of `db.mjs:259`), and orders
unseen first, shuffled, as `usePracticeSession.ts:65-82`. It also deletes the learner's finished
sessions older than 90 days (max 20).

Concurrency outcomes: two different answers to one version give one write and one
`version_conflict` (or `session_busy`); an identical retry replays; two starts give one session
(partial unique index); finish racing submit serializes on the row. A web `/api/attempts` write
outside the session does not touch the session; progress stays latest-attempt-wins.

## Pool and latency budget

Bearer check: one statement on the auth pool (4), released before the tool runs. Submit: about 9
round trips on one app connection (6); at 20 ms per transaction one pod sustains far above the
15-learner fixture. The role limit 30 stays: 2 pods x 10 plus migration and Jobs. Pool wait
timeout (5 s) maps to `temporarily_unavailable`. Separate constraint for A5: 600/min per client
address is shared by all users behind one vendor's egress; measure before raising, and raising
it is its own reviewed change.

## Tools (`/mcp/me` only, registered only with the flag)

Common: `additionalProperties:false`; `uuid` = string format uuid; no user field.

```json
{"academy_start_session": {"required":["courseId","idempotencyKey"], "properties":{
   "courseId":{"type":"string","pattern":"^[a-z0-9][a-z0-9-]{0,62}$"},
   "mode":{"enum":["practice","mock_exam"],"default":"practice"},
   "filter":{"enum":["remaining","mistakes","all"],"default":"remaining"},
   "size":{"type":"integer","minimum":1,"maximum":50,"default":10},
   "replaceActive":{"type":"boolean","default":false},
   "idempotencyKey":{"type":"string","format":"uuid"}}},
 "academy_get_session": {"oneOf":[{"required":["sessionId"]},{"required":["courseId"]}],
   "properties":{"sessionId":{"format":"uuid"},"courseId":{"type":"string"},
   "mode":{"enum":["practice","mock_exam"]}}},
 "academy_submit_answer": {"required":["sessionId","expectedSessionVersion","questionId",
   "questionRevision","idempotencyKey"], "oneOf":[{"required":["optionId"]},{"required":["skip"]}],
   "properties":{"sessionId":{"format":"uuid"},"expectedSessionVersion":{"type":"integer","minimum":1},
   "questionId":{"type":"string","pattern":"^q-[a-z0-9]{12}$"},"questionRevision":{"type":"string","pattern":"^[0-9a-f]{64}$"},
   "optionId":{"enum":["a","b","c","d"]},"skip":{"const":true},"idempotencyKey":{"format":"uuid"}}},
 "academy_finish_session": {"required":["sessionId","expectedSessionVersion"],
   "properties":{"sessionId":{"format":"uuid"},"expectedSessionVersion":{"type":"integer","minimum":1}}},
 "academy_session_results": {"required":["sessionId"], "properties":{"sessionId":{"format":"uuid"},
   "cursor":{"type":"integer","minimum":0},"limit":{"type":"integer","minimum":1,"maximum":10,"default":5}}}}
```

Outputs. `snapshot`: `{sessionId, mode, courseId, filter, status, finishedReason?,
sessionVersion, bankVersion, expiresAt, counts:{total,answered,correct,skipped,
withdrawn,remaining}, currentItem: null | {position, questionId, questionRevision, domainTitle,
stem, options:[{id,text}]}}`. start returns `{snapshot, resumed}`; get returns `{snapshot}` (by
`courseId`: the active session, else `not_found`); submit returns `{feedback, snapshot,
replayed}` with `feedback` = null for a skip, else `{questionId, selectedOptionId, correct,
correctOptionId, options:[{id,correct,explanation}], sources:[{title,url, excerpt}]}`; finish
returns `{snapshot, summary:{byDomain[]}}` and repeats harmlessly on a finished session; results
returns `{summary, items[], nextCursor}` where only answered items carry feedback and withdrawn
items carry id and the learner's outcome but no text.

No `academy_resume_session`: start returns the active session and get finds it by course. Tool
total becomes 8 with catalog, course, progress and these five, leaving room within ~12-14 for
A3.

| Tool | readOnly | destructive | idempotent | openWorld | visibility | scope |
| --- | --- | --- | --- | --- | --- | --- |
| start | false | false | true | false | model, app | practice.read + write |
| get | true | false | true | false | model, app | practice.read |
| submit | false | false | true | false | app only | practice.read + write |
| finish | false | true | true | false | model, app | practice.read + write |
| results | true | false | true | false | model, app | practice.read |

`finish` is marked destructive because it ends the pass irreversibly.

## Errors and the A6 conflict contract

Tool errors keep `typedError` (`isError`, `structuredContent.error.code`) and may add
`snapshot`. With snapshot: `version_conflict`, `stale_item`, `question_unavailable`,
`session_finished`, `item_already_answered`, `answer_not_confirmed` (missing, wrong or expired
proof). Without: `not_found`, `invalid_input`, `unknown_option`, `mode_not_available`,
`no_eligible_questions`, `idempotency_conflict`, `session_busy`, `temporarily_unavailable`. HTTP
level: 401 `invalid_token`, 403 `insufficient_scope`, 429.

Contract for A6: a snapshot is built only after the ownership check, by the same serializer as
`get`, so it can leak nothing `get` would not. A conflict writes nothing. The client replaces
its state, tells the learner the session moved, and waits for a new selection; it must not
resend. Web routes return 409 with the same body. An unreadable store is
`temporarily_unavailable`, never an empty or finished session.

Quarantine mid-session: a withdrawn or changed current item yields `question_unavailable` for a
submit on it, and `get` already offers the next eligible one; nothing is persisted, so a second
pod with the older bundle during a rolling update, or a content rollback, loses nothing. Past
attempts stay.

## What app-only visibility can and cannot guarantee

MCP Apps 2026-01-26 says a host MUST hide `visibility:["app"]` tools from the model and MUST
reject app calls to tools without `"app"`. That is a duty of the host. The server receives the
same bearer and the same `tools/call` whether the view, the model, a script or a non-Apps client
sent it; client capabilities are self-declared. Visibility, annotations and an `answered_via`
label are therefore not authorization and not proof of a learner gesture.

The only server-verifiable learner action available today is the first-party web session. For
MCP the recommendation (D2) is layered and honest about its limit: (1) scored writes only for
client ids on a reviewed allowlist of hosts that A2 proved to honor visibility and to keep
result `_meta` from the model; (2) an answer proof in `_meta["ai.mctl.academy/answerProof"]`
only, never in text or `structuredContent`: `exp` plus HMAC over (user, client, session,
position, version, revision, exp), key derived by HKDF from `BETTER_AUTH_SECRET`, 30 min, single
use through the version, replay of a committed key accepted; (3) other clients can read sessions
but get `answer_not_confirmed` and a web link. This stops a model that sees only tool results.
It does not stop a malicious or non-conforming allowlisted host, or a learner asking an
assistant which option to choose. No certification or proctoring claim; keys are public in this
repository and the web bundle, so withholding them is spoiler protection only. This resolves the
carried #634 review gate (2026-11-28) only if the owner accepts the residual risk; otherwise MCP
stays read-only for sessions.

## Scopes, step-up, revocation

Proposed, granted to nobody: `academy:practice.read` (session questions, the learner's own
selections and results) and `academy:practice.write` (create, answer, finish).
`academy:progress.read` stays the baseline of `/mcp/me` and is never widened.

Migration without pre-granting: keep `MCP_AUTH_INVARIANTS.scopes` as the baseline challenge; add
a separate `practiceScopes` list used only when the flag is on, in the provider's allowed scopes
and in the per-tool 403 challenge (baseline plus the missing ones). Do not add them to PRM
`scopes_supported` or the 401 challenge, so a new connection is not asked for write by default.
A per-tool check runs in the router before the SDK on effective scopes = token scopes
intersected with consent scopes. The consent page needs labels, per-scope copy and a matching
PRIVACY.md: the current "cannot read your answers, the questions" is false for a practice grant.
Disconnect removes the whole grant, as today; re-connecting returns to baseline. Existing
tokens, refresh tokens and operator client rows are not rewritten.

Unproven, must be shown locally before any GO: provider 1.7.29 re-prompts consent for a superset
request and does not auto-extend; how CIMD client rows acquire allowed scopes; how operator rows
(frozen, `conflict` on change) are updated; whether ChatGPT and Claude perform step-up on a 403
challenge (A2).

Revocation: next call is refused by `bearer.mjs`; in-flight writes are ordered by step 4.
Sessions are learner data, not client data: they survive disconnect (so another host resumes)
and die with clear history or account deletion. `client_id` is plain text with no FK and goes
with the session. New stored data (selected option, session history) needs a PRIVACY.md row.
Backups keep it about 14 days.

## Threat model

| Threat | Control | Residual |
| --- | --- | --- |
| IDOR, id guessing | user from token/session; predicate on every read; uniform `not_found` | none known |
| Cross-client use of one learner's session | intended; scope-checked | another consented app sees the session |
| Model or script answers | D2 layers; provenance per item | conforming-host trust |
| Replay, duplicate, reorder | key+hash, version, item identity, one transaction | none known |
| Stale card answers another question | `questionId`+revision+version | none known |
| Answer/spoiler leak | one serializer; leak scan over all payloads and errors | keys public elsewhere |
| Scope creep | no PRM/401 advertisement; consent; effective-scope check | host may request all it learns |
| Revoke or erase race | consent lock; learner lock; trigger; cascades | old-image window during rollout |
| Withdrawn content served | eligible bundle only; per-pod check | version skew minutes in rollout |
| Prompt injection from content | reviewed content; tools take ids only | host-side |
| Log leakage | method/path/status/code only; no ids, args, proofs | none known |
| Pool exhaustion, flooding | try-lock, timeouts, limits, size caps | shared vendor-IP bucket |
| CSRF on web routes | same-origin check, SameSite cookie | as today |
| Content redistribution to third parties | D3 gate before any MCP text | host retention outside our control |

## Rollout, rollback, GO/NO-GO

Flags, exactly `on` or off: `ACADEMY_SESSIONS` (runtime and web routes), `ACADEMY_MCP_SESSIONS`
= `off|read|write` (requires the former and `ACADEMY_MCP_AUTH`). The migration ships first,
inert. Order: dark release; web routes with synthetic accounts; MCP read after D1-D3 and the
step-up proof; write after D2 evidence from A2 and a pilot GO. Rollback: flag off, then image
rollback; tables stay (the trigger keeps erasure correct). Prove that the old image boots with
the newer migration recorded. `down` is a manual, last resort and discards sessions, not
attempts. Scope grants made meanwhile become inert when the flag is off; removing them is an
operator action with its own GO.

- GO now: independent review of this proposal.
- NO-GO implementation: until the owner decides D1-D4 and approves a fresh digest; A2 (#705)
  must be done, per the manifest.
- NO-GO MCP write activation: without step-up proof, host visibility and `_meta` evidence,
  revised consent copy and PRIVACY.md, content permission, #672 observability, and p95 <= 200 ms
  on the fixture.
- Stop and roll back on any isolation violation, pre-answer key leak, or a write without
  consent.

## Open owner decisions

1. D1 Scopes: (a) `practice.read` + `practice.write`; (b) one `academy:practice`; (c) reuse
   `progress.read` (breaks consent). Recommend (a).
2. D2 MCP learner authority: (a) allowlisted hosts + view proof; (b) MCP answers unscored until
   confirmed on the web; (c) MCP sessions read-only; (d) trust any consented client. Recommend
   (a), (c) per host where A2 cannot prove it.
3. D3 Content: let stems, options and, after answering, explanations and excerpts reach
   third-party hosts under `content/LICENSE`, noted in LEGAL.md? Recommend yes: authenticated,
   per session item, no bulk export.
4. D4 Step-up exposure: advertise practice scopes only in the per-tool 403. Recommend yes;
   revisit per host from A2 evidence.
5. D5 Existing operator clients: new rows or an explicit reviewed per-client scope update.
   Recommend that; never bulk.
6. D6 Web: ship web routes in A4, switch the practice screen in A6. Recommend yes.
7. D7 Size and filter: default 10, max 50, `remaining` (web runs the whole queue). Recommend
   yes; A6 may raise the web maximum.
8. D8 Feedback: all four explanations after the first answer instead of the web's per-click
   reveal. Recommend yes.
9. D9 Retention: 30 idle days to expiry, finished sessions purged after 90 days at the next
   start (a learner who never returns keeps them until clear or account deletion). Recommend
   yes, stated in PRIVACY.md.
10. D10 Disconnecting an app keeps sessions. Recommend yes.
