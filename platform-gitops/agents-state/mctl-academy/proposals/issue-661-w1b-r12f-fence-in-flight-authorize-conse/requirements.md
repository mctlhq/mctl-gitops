# W1b R12f: fence in-flight authorize and consent across revoke and re-consent

## Context

Issue #661 (P1 security; child of #637, epic #634; follow-up to #656 and merged
#657, released in 0.1.107) asks for the residual race the #656 proposal recorded
as undecided to be eliminated, not accepted. This revision answers the
independent review of 2026-11-30
(mctlhq/mctl-academy#661, comment 7292029560; verdict REQUEST CHANGES). The owner
authorized research and a proposal amendment only. Implementation needs a new,
digest-bound approval.

Source is pinned to `mctlhq/mctl-academy`
`f528d1fcdf9b271495206da4bd3efafb863b4c91` and
`@better-auth/oauth-provider` 1.7.29. Findings below were reproduced, and the
proposed fix prototyped, on PostgreSQL 16.16 and 17.12 with synthetic data
(evidence in design.md, "Evidence"). The prototype is research output. It is not
pushed anywhere and is not the implementation.

What was observed on unchanged code, with deterministic holds:

- A consent submission that started before a revocation, and had not yet read the
  consent, **recreates the consent and receives a code** after the revocation,
  with no second consent. The next authorize then skips the consent page and
  returns a code. This is worse than the residual #656 described.
- A submission held after reading the consent, just before its update, changes
  nothing after a revocation alone (the update matches no row). If the learner
  consented again meanwhile, it receives a code under that later consent.
- A broad submission held before its update, while the learner narrows the
  consent, **widens it again** and receives a code. An authorize held before its
  code insert receives a code after "narrow, then widen".
- Two parallel first-time submissions leave two consent rows for one pair.

The previous revision of this proposal closed none of the consent-row cases and
accepted the narrow-then-widen case. It was never prototyped. It is replaced.

## Definitions

- **Request start**: the moment the server takes the database snapshot for an HTTP
  request, before better-auth handles it. Not the moment a page was rendered or a
  browser sent bytes.
- **Grant change** of a (user, client) pair: a consent row inserted, deleted, or
  updated so that its `referenceId`, scopes, resources or requested claims
  differ (a consent can never change its pair); or a revocation through the
  connections route, even one that finds no
  consent row. A re-approval that changes none of these is not a grant change.
- **Stale** write: a consent write or authorization code insert made by a request
  for whose pair another request, or any unfenced actor, committed a grant change
  that the request's start snapshot does not see. A change recorded by another
  database cluster (carried over by a logical restore) is history, never a reason
  to call a write stale.

## User stories

- AS a learner who revokes a connected app I WANT nothing that was already in
  flight to restore my consent or produce a code SO THAT revocation means what it
  says, even if I connect the same app again a moment later.
- AS a learner who reduces what an app may do I WANT no older request to widen it
  again SO THAT my latest choice holds.
- AS a learner who authorizes again afterwards I WANT that new request to succeed
  SO THAT the fence never locks me out.
- AS the platform owner I WANT the fence enforced in the database, fail-closed,
  with no timestamps and no weaker provider validation SO THAT G1b-B5 can be
  closed on evidence.
- AS an operator I WANT a reversible migration with bounded locking and a stated
  rollback order SO THAT rollout and rollback are safe with `ACADEMY_MCP_AUTH`
  off in production.

## Acceptance criteria (EARS)

### Request stamp

- WHEN `ACADEMY_MCP_AUTH=on` and a request reaches `handleAuthRequest`
  (server/auth.mjs:367) for `/oauth2/authorize`, `/oauth2/consent`,
  `/oauth2/continue`, `/callback/*` (after the ZITADEL rewrite) or `/sign-in/*`,
  THE SYSTEM SHALL, before better-auth handles it, create a request stamp: a
  server-generated random nonce and `pg_current_snapshot()`, held in a
  request-scoped AsyncLocalStorage store.
- WHILE `ACADEMY_MCP_AUTH` is not `on` THE SYSTEM SHALL issue no capture query,
  register no verification hook and no schema field. The flag-off options
  fingerprint stays byte-identical.
- IF the capture fails for `/oauth2/consent` THEN THE SYSTEM SHALL answer 503
  `temporarily_unavailable` and write nothing.
- IF the capture fails for any other path THEN THE SYSTEM SHALL handle the request
  without a stamp: GitHub, Google and ZITADEL sign-in still succeed, and no
  authorization code is stored (the provider answers its `server_error`
  redirect).

### Carrying the stamp

- WHEN better-auth writes an `oauthConsent` row through its adapter THE SYSTEM
  SHALL carry the stamp in the same statement, in the transient column
  `academyFence`, declared as a plugin schema field. A client cannot supply it.
- THE SYSTEM SHALL store `academyFence` as NULL in every row, always.
- WHEN better-auth creates an authorization code row (identifier
  `^[A-Za-z0-9_-]{43}$`, value starting `{"type":"authorization_code",`) THE
  SYSTEM SHALL append the stamp as the last member `academy_fence`, leaving every
  earlier byte unchanged.
- WHEN better-auth writes any other `verification` row THE SYSTEM SHALL store its
  identifier and value exactly as better-auth passed them.

### Database fence

- WHEN a grant change commits THE SYSTEM SHALL record, in the same transaction,
  the changing transaction id, the identifier of the database cluster and the
  changing request's nonce (NULL for a deletion, a revocation or an unfenced
  writer) in the pair's row of `academy_oauth_pair_fence`.
- IF the recorded cluster identifier differs from the current cluster's THEN THE
  SYSTEM SHALL treat the record as seen.
- WHEN an unfenced change commits and the pair's record names the same transaction
  id under another cluster identifier THE SYSTEM SHALL still record the change.
- IF a stamped consent insert or update is stale THEN THE SYSTEM SHALL skip it: no
  row is inserted or changed.
- IF a stamped authorization code insert is stale THEN THE SYSTEM SHALL store no
  code and no ledger row.
- IF a request was stale for its own consent write THEN THE SYSTEM SHALL also
  store no code that the write would have justified.
- WHEN a request's own consent write narrows or creates the consent THE SYSTEM
  SHALL issue that request's code, provided no other change intervened.
- IF an `oauthConsent` update changes `userId` or `clientId` THEN THE SYSTEM
  SHALL reject it, stamped or not, setting `userId` to NULL included. This
  replaces #656 R21 ("a move revokes the old pair") with "a move is impossible".
- A stamped consent write SHALL touch one row per pair in a transaction, as the
  provider's update by id does. After the first changed row the pair's record names
  this transaction, which the request's snapshot cannot see, so a further stamped
  write of the pair in the same transaction, such as the second duplicate row of a
  multi-row `UPDATE`, is skipped without an error and keeps its old scopes.
- IF an `oauthConsent` insert, or an update that is not a pure removal of access,
  carries no stamp THEN THE SYSTEM SHALL reject it. A pure removal keeps
  `referenceId` and leaves scopes, resources and claims as arrays (or NULL for the
  last two) that are subsets of the old ones. An unstamped deletion or pure removal
  is written and recorded as a grant change.
- IF a code row carries no stamp or an unreadable one THEN THE SYSTEM SHALL reject
  it, without echoing the value.

### Answers

- WHEN a stale request is refused THE SYSTEM SHALL answer through the provider's
  own branches: either its redirect back to the consent page, or its redirect to
  the registered `redirect_uri` with `error=server_error`, `state` and `iss`.
  Never a code.
- THE SYSTEM SHALL change no provider validation step and SHALL NOT patch or fork
  `@better-auth/oauth-provider` or `better-auth`.
- Remaining non-protocol answers (empty 500, nothing stored) are limited to the
  cases listed in design.md, "Answers".

### Preserved properties

- THE SYSTEM SHALL keep: the #656 ledger fence on exchange and refresh;
  revocation in one transaction; idempotent
  `DELETE /api/account/connections/:clientId` (204 in every case, except that the
  race of exception 3 below can make it answer 500 if its single retry fails too);
  `offline_access` refresh tokens surviving ordinary sign-out; session-bound
  access tokens deleted with their session; per-user and per-client isolation;
  the blocked paths in `MCP_AUTH_INVARIANTS`.
- THE SYSTEM SHALL keep the lock order user, client, **pair advisory lock**,
  consent, **pair record**, ledger, refresh rows, access rows, code row, on every
  path except the foreign-key cascades of a parent deletion (design.md).
- THE SYSTEM SHALL take the pair lock, shared for code and token inserts and
  exclusive for a revocation and a consent insert, before locking consent rows, so
  that the order in which a statement visits several rows of one pair does not
  matter.
- WHEN any two of code insert, consent insert, consent update, revocation,
  consent deletion, account deletion, client deletion, sign-out, token insert,
  refresh-family delete and code-replay delete run concurrently, including for a
  pair with duplicate consent rows, THE SYSTEM SHALL produce no deadlock and no
  failed revocation, deletion or sign-out. The exceptions, all in design.md, "Not
  covered":
  1. a bare multi-row statement on `oauthConsent` without the pair lock, on a pair
     with duplicate rows, has no ordering guarantee (observed deadlock only
     against a parent deletion, older than this change; D2 operator rule);
  2. older than this change, where the database's internal foreign-key triggers
     fire in an unfavourable order, sign-out can deadlock with an account
     deletion, a client deletion, or anything that deletes a pair's refresh rows
     and then its access rows (revocation, consent deletion, narrowing). Either
     side can be the victim;
  3. a PostgreSQL row-lock race, a defect older than this change, can grant the
     parent `KEY SHARE` while a deletion holds the parent `FOR UPDATE`. A
     transaction that then waits for a consent row the deletion locked deadlocks
     with the account or client deletion, and either side can be the victim:
     - a code insert (observed under stress, also on the #656 schema) or a token
       insert (by reading the code);
     - **exposure added by this change**, because the pair lock takes that `KEY
       SHARE`: a route revocation of a pair with a consent row (reproduced by the
       independent review against account deletion, the deletion the victim), and
       a manual write under the D2 operator rule.
- WHEN two authorizations of an already consented pair run concurrently, with no
  grant change between them, THE SYSTEM SHALL issue both.
- WHEN an account is deleted THE SYSTEM SHALL delete its fence rows.
- WHEN codes stored before the migration are exchanged THE SYSTEM SHALL treat them
  as before.

### Migration

- IF a lock wait exceeds `lock_timeout` (5 s) or any step fails THEN THE SYSTEM
  SHALL roll the migration back and leave the previous schema unchanged.
- THE SYSTEM SHALL provide a `down` that restores the #656 schema exactly and
  does not deadlock with account deletion or an application transaction on
  `user`.

### Rollback, restore and release

- WHEN the application is rolled back THE OPERATOR SHALL first set
  `ACADEMY_MCP_AUTH` off, then observe it off on every pod, and only then deploy an
  earlier image. The flag stays off while any earlier image serves.
- THE migration file SHALL stay in every later image, including one that reverts
  the code.
- WHEN the database is restored THE OPERATOR SHALL restart the application; after a
  logical copy into a cluster with the same system identifier and a lower
  transaction counter, SHALL also clear the records with the application stopped
  (design.md, "Restore").
- WHILE the database cluster undergoes a major version upgrade THE OPERATOR SHALL
  keep the application stopped, or `ACADEMY_MCP_AUTH` off on every pod with no
  earlier request still in flight.
- BEFORE a separately approved release carrying the migration THE OPERATOR SHALL
  confirm that the application role has `EXECUTE` on `pg_control_system()`. Without
  it a revocation fails, and so does the deletion of an account or client that has
  a consent row, the account case with the flag off too (the revocation route is
  mounted only with the flag on).
- BEFORE a separately approved release carrying the migration, THE release gate of
  design.md SHALL be satisfied. The user, consent, verification and token triggers
  act with the flag off.

## Relation to #634 G1b-B5 and #656 / gitops#3120

- #634 G1b-B5 requires, before any deployed grant, "a tested consent-generation
  fence or ... a separate explicit owner risk decision based on demonstrated
  behavior and updated UX/threat model", with no assumed 600 s bound, and states
  that generic task 11 approval does not decide it. This proposal takes the first
  branch and relies on no time bound. It does not cover D1 or D2: D1 is a remainder
  of P1 R1, and the review of 2026-11-30 (comment 7292029560) forbids accepting a
  residual silently. **B5 stays open** until (a) an implementation is merged with
  the tests of tasks.md green on its head, **and** (b) the owner's answers to D1 and
  D2 are recorded on #661 and referenced from #634. Green tests alone do not close
  it, and approving this proposal does not close it.
- B5's description ("a pre-revoke authorize/consent request able to create a code
  after a new covering consent") understates the demonstrated behaviour: no new
  consent is needed on the create branch. The owner may want the B5 text updated;
  this proposal does not edit #634.
- gitops#3120 (merge `54a5a0e1d`) amended the #656 proposal. Its
  requirements.md:171-181 record the residual this proposal removes, and its
  tasks.md:114-116 (R12f) assert today's outcome; R12f is inverted here. Its
  requirements.md:153-155 already require that nothing is issued after a removal
  "however long a request that started before the removal stays in flight, and
  whether or not the learner grants the same client again": the code fence is what
  makes that true. The residual text also says the stale code "grants nothing
  that a fresh authorization under the new consent would not". That does not hold
  for the consent-restoring and re-widening cases above.
- **#656 behaviour this proposal replaces**, all of it also with the flag off
  except where the flag gates the path:
  - R12d and R12f: a request overtaken by a change gets the `server_error`
    redirect and no code (R12f is inverted);
  - R21: a consent can no longer be moved to another user or client, and it can no
    longer be detached by setting `userId` to NULL. #656 allowed both and revoked
    the old pair; both are now rejected, so the pair-change branch of the #656
    trigger is unreachable. Nothing needs either: the `userId` foreign key is `ON
    DELETE CASCADE` (migrations/1755200000000_oauth-provider-schema.mjs:144); the
    provider's two consent updates set only grant fields and `updatedAt`
    (authorize-BNRNu0Vn.mjs:267-278, and :6756-6766 whose request body admits only
    `scopes`, :6787-6790); the connections route only deletes
    (server/routes/account-connections.mjs:41);
  - a consent insert or widening update without a stamp, and a code row without
    one, were accepted and are rejected, manual SQL included;
  - a stale consent write or code insert is skipped without an error, so a
    parallel first-time submission yields one code and one `server_error`;
  - code and token inserts take the pair lock (replaced
    `academy_oauth_lock_consent`), so they wait behind a revocation or a consent
    insert of the pair, and a code insert also needs the pair's record;
  - a consent deletion records a change, so every path that deletes a consent
    needs `EXECUTE` on `pg_control_system()`;
  - a route revocation now takes `KEY SHARE` on the user and client rows (#656 took
    no parent row lock), which exposes it to the race of exception 3.
- B1, B2, B3, B4 and B6 are unchanged. B6 (ledger cleanup) must never delete
  `academy_oauth_pair_fence` rows; #634 should record that constraint on B6, and a
  release prerequisite for this migration like its "Task 11 release prerequisite".
  This proposal edits neither.

## Owner decision items (approval of this proposal does NOT cover them)

Each needs an explicit answer, recorded separately. B5 cannot close without the
answers to D1 and D2, and no real client is connected before all three.
**D1 is best answered together with the approval of this proposal:** a "no" changes
the design (a generation would have to be bound into the signed consent query), so
an implementation approved first could be the wrong one.

- **D1. A consent page rendered before a revocation and submitted after it is a
  new grant, and so is every further submission of the same signed query.**
  Reproduced on the prototype (tests F16, F17): the submission starts after the
  revocation, so it is fresh by definition. One signed query can be submitted
  repeatedly, also after later narrowings and revocations, until its `exp`, 600 s
  after it was signed (provider `signParams`, `codeExpiresIn ?? 600`; expiry is
  checked by `verifyOAuthQueryParams`). F17 submits it after a narrowing and after
  two further revocations; the refusal after `exp` was read in the provider, not
  tested. All of it needs the learner's own signed-in session on Academy's origin;
  a client cannot do it alone. Closing it requires binding a generation into the
  signed consent query; no way to do that without changing provider behaviour was
  prototyped. Recommended: accept, and state it in the consent UI task.
- **D2. A bare SQL `DELETE` on `oauthConsent` is not fenced against a consent row
  being inserted at the same moment** (12 cases per version in the interleaving
  matrix, across the unconsented, granted and duplicated seeds). The deleted rows'
  grants are revoked; the concurrently inserted row **survives, so the learner's
  next authorize issues a code with no consent page**. No application path does
  this: the connections route takes the pair lock first, account and client
  deletion are serialized on the parent row (under the race of design.md, "Not
  covered (3)", a consent insert can be admitted while a deletion holds the parent:
  it commits and the deletion's cascade removes the row), and the provider's delete
  endpoint is
  blocked. Recommended: accept with an operator rule for any manual write to a
  pair's consent, run as the database owner (the functions are revoked from
  `public`) in **one transaction** (the lock is released at its end):
  `BEGIN; SELECT academy_oauth_lock_pair(u, c); DELETE ...;
  SELECT academy_oauth_revoke_pair(u, c); SELECT academy_oauth_fence_bump(u, c);
  COMMIT;`. Run statement by statement in autocommit it protects nothing. The lock
  takes the parent `KEY SHARE`, so under that race it or a concurrent account or
  client deletion can fail with `40P01` and has to be repeated.
- **D3. Changed learner-visible behaviour.** Submitting a **first-time** consent
  form twice in parallel yields one code and one `error=server_error` redirect
  (30 of 30 runs on PostgreSQL 16 and on 17; f528d1f answered two codes and left
  two consent rows in 29 of 30 on 17). Re-approving an **existing** consent twice
  in parallel still yields two codes (30 of 30 on both). An authorize that overlaps
  a grant change of the same pair is refused although its scopes may be covered.
  The consent UI does not exist at `f528d1f`; its task must block double submission
  and handle both answers. Recommended: accept.

## Out of scope

- OAuth activation in any deployed environment, any real OAuth client or account,
  any production change, release, tag or merge.
- Other G1b blockers and publication gates.
- Changing, forking, patching or upgrading better-auth or its provider.
- Answers of the token endpoint on a refused exchange or refresh (#656, empty
  500).
- Revoking issued tokens when only resources or requested claims are narrowed
  (the #656 trigger compares scopes only,
  migrations/1755300000000_oauth-revocation.mjs:141-151). Whether the provider can
  produce such a narrowing in Academy's single-resource setup was not verified.
- Any timestamp- or TTL-based fence.

## Open questions

- Whether `ACADEMY_MCP_AUTH` is on in production was not observed. It is not set
  in the service's GitOps values at the time of the first investigation; runtime
  environment was not read. The rollout rule in design.md requires it to be off
  while images are mixed.
- The older sign-out deadlocks (account deletion, client deletion, revocation and
  the other token sweeps) should get their own issue; whether any deployed
  database has an unfavourable trigger order was not read.
- Whether the PostgreSQL row-lock race (design.md, "Not covered (3)") is known or
  fixed upstream was not checked; reporting it is the owner's decision.
- Whether `/sign-in/*` is needed in the capture set. No enabled endpoint under it
  was found that issues a code without a redirect. It is kept for fail-closed
  coverage at one extra query per sign-in POST.
