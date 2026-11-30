# W1b R12f: fence in-flight authorize and consent across revoke and re-consent

## Context

Issue #661 (P1 security; child of #637, epic #634; follow-up to #656 and merged
#657, released in 0.1.107) asks for the residual race the #656 proposal recorded
as undecided ("Known residual, not accepted by approving this proposal",
issue-656 requirements.md:171-180) to be eliminated, not accepted. The owner
decision of 2026-11-30 is GO_RESEARCH: one investigation, then a separate
digest-bound approval before anything is implemented.

The race: `@better-auth/oauth-provider` 1.7.29 reads the learner's consent without
a lock (`findConsent`, authorize-BNRNu0Vn.mjs:8899) and stores the authorization
code in a later, separate statement (`createVerificationValue`, :8947). Migration
`1755300000000_oauth-revocation` registers the code in the grant ledger only after
checking that *some* consent covers the scopes (`academy_oauth_lock_consent`,
migrations/1755300000000_oauth-revocation.mjs:55-66 and :84). So an authorize or
consent request that read the consent before a revocation can still store a code
if the learner grants the same client again before the insert. The ledger fences
every code exchange and refresh after a revocation (#656). It cannot fence this
case, because nothing records which consent the request read. This proposal adds
that record: a generation fence that ties every new code to the database state
its request started from.

## User stories

- AS a learner who revokes a connected app I WANT no request that was already in
  flight when I revoked to produce a code SO THAT revocation means what it says,
  even if I connect the same app again a moment later.
- AS a learner who connects an app again after revoking it I WANT that new
  authorization to succeed normally SO THAT the fence never locks me out.
- AS the platform owner I WANT the fence enforced in the database, fail-closed,
  with no timestamps and no weaker provider validation SO THAT the G1b-B5 blocker
  can be closed on evidence rather than accepted as a risk.
- AS an operator I WANT a reversible migration with bounded locking SO THAT
  rollout and rollback are safe while `ACADEMY_MCP_AUTH` stays off in production.

## Acceptance criteria (EARS)

### Generation capture

- WHEN `ACADEMY_MCP_AUTH=on` and a request reaches `handleAuthRequest`
  (server/auth.mjs:367) on a path that can issue an authorization code
  (`/oauth2/authorize`, `/oauth2/consent`, `/oauth2/continue`, `/callback/*`
  after the ZITADEL rewrite, `/sign-in/*`) THE SYSTEM SHALL, before
  better-auth handles the request, capture the database's current MVCC snapshot
  (`pg_current_snapshot()`) into a request-scoped AsyncLocalStorage store.
- WHILE `ACADEMY_MCP_AUTH` is not `on` THE SYSTEM SHALL issue no capture query and
  register no verification hook. Flag-off behaviour and the flag-off options
  fingerprint stay byte-identical.
- IF the capture query fails THEN THE SYSTEM SHALL let the request continue
  without a snapshot, so ordinary GitHub, Google and ZITADEL sign-in is
  unaffected. Any authorization code that request tries to store SHALL then be
  refused.

### Stamping

- WHEN better-auth creates a `verification` row whose identifier matches
  `^[A-Za-z0-9_-]{43}$` and whose value starts with
  `{"type":"authorization_code",` THE SYSTEM SHALL append the captured snapshot to
  the value as the member `"academy_fence"`, leaving every existing member and the
  value's prefix byte-identical.
- IF such a row is created with no captured snapshot in scope THEN THE SYSTEM SHALL
  refuse the creation (fail-closed). No code is stored.
- WHILE any flag value THE SYSTEM SHALL store every `verification` row that is not
  an authorization code exactly as before.

### Database fence

- WHEN an `oauthConsent` row with a non-null `userId` is inserted, or updated so
  that it names a different pair, THE SYSTEM SHALL ensure that a
  `academy_oauth_pair_fence` row exists for the (new) pair, in the same
  transaction.
- WHEN an `oauthConsent` row is deleted by any path, or its `userId` or `clientId`
  changes, THE SYSTEM SHALL record `pg_current_xact_id()` of that transaction as
  the old pair's `revoked_xid`, in the same transaction as the existing
  `academy_oauth_revoke_pair` cascade.
- WHEN an authorization code row is inserted THE SYSTEM SHALL, after the existing
  `academy_oauth_lock_consent` check and before the ledger insert, take a `FOR
  SHARE` lock on the pair's fence row. It SHALL reject the insert with
  `oauth grant revoked` (SQLSTATE P0001) IF the row is missing, OR `academy_fence`
  is missing or unreadable, OR `revoked_xid` is set and
  `pg_visible_in_snapshot(revoked_xid, academy_fence)` is false.
- WHEN an authorize request or a consent submission started before a revocation
  committed THE SYSTEM SHALL store no code and no ledger row for it, whatever
  happens in between: revoke alone, revoke followed by a full or narrower fresh
  consent, account deletion, or client deletion.
- WHEN an authorize request or a consent submission starts after a revocation
  committed, and a consent covering its scopes exists, THE SYSTEM SHALL issue the
  code exactly as today.
- WHILE a pair has never been revoked (`revoked_xid` is null) THE SYSTEM SHALL issue
  codes exactly as today.
- WHEN a consent is narrowed in scope only (same pair) THE SYSTEM SHALL keep the
  existing `academy_oauth_revoke_pair` behaviour and SHALL NOT advance the fence.
  A consent submission that narrows the learner's own consent therefore still
  receives its code.

### Preserved properties

- WHILE the fence is installed THE SYSTEM SHALL keep: the #656 ledger fence on
  exchange and refresh; revocation atomicity (one transaction); the lock order
  user, client, consent, **pair fence**, ledger, refresh rows, access rows, code
  row; idempotent `DELETE /api/account/connections/:clientId` (204 in every case);
  `offline_access` refresh tokens surviving ordinary sign-out (`ON DELETE SET
  NULL`); session-bound access tokens deleted with their session; per-user and
  per-client isolation; the blocked-path list in `MCP_AUTH_INVARIANTS`;
  every validation step of the provider.
- WHEN a code insert, a revocation, a narrowing, an account deletion, a client
  deletion or a sign-out run concurrently THE SYSTEM SHALL NOT fail any of the
  latter four because of a deadlock. The code insert may wait at most for one
  conflicting revocation of the same pair.
- IF the migration's `lock_timeout` (5 s) is exceeded or any step fails THEN THE
  SYSTEM SHALL roll the whole migration back and leave the #656 schema unchanged.
- WHEN codes that were stored before the migration are exchanged THE SYSTEM SHALL
  treat them exactly as before: the fence checks only new code inserts.

## Out of scope

- OAuth activation (`ACADEMY_MCP_AUTH=on`) in any deployed environment, any real
  OAuth client, any real account, any production change, release, tag or merge.
- Other G1b blockers and publication gates. They stay open and unchanged.
- Changing, forking or patching `@better-auth/oauth-provider` or `better-auth`.
  Upgrading either is a separate change.
- Consent rows themselves. The fence governs codes, not consent writes. See the
  residual "stale consent resurrection" under Open questions.
- Any timestamp- or TTL-based fence. The 600 s code lifetime is not relied on.

## Open questions

- **Stale consent resurrection (residual, needs owner decision).** A consent
  submission (`POST /oauth2/consent`) that started before a revocation, and whose
  upsert runs after it, recreates an `oauthConsent` row (provider :254, :279-285).
  The fence refuses that request's code, so nothing is issued by it. The recreated
  consent row stays, though: it is listed in Connected apps, and a later fresh
  authorize by the same client can skip the consent page. This needs the learner's
  own signed-in session to click Accept on Academy's same-origin consent page while
  revoking in parallel, so a client cannot trigger it alone. The proposal records it
  and does not close it. Closing it would mean running the whole consent request in
  one REPEATABLE READ transaction (see design Alternatives, option C). That has not
  been proved against provider 1.7.29.
- Whether `/sign-in/*` belongs in the capture set. No sign-in endpoint that sets a
  session cookie without a redirect (email or ID-token sign-in) is enabled today.
  It is included for fail-closed coverage, at the cost of one extra query per
  sign-in POST. Without it, a code issued through the provider's post-sign-in hook
  (authorize-BNRNu0Vn.mjs:7644-7667) on such a path would be refused (500), never
  issued unfenced.
- Whether `ACADEMY_MCP_AUTH` is on in production could not be observed. It is
  absent from `services/labs/mctl-academy/values.yaml`, but runtime env was not
  read. The rollout analysis assumes off and stays safe if on (fail-closed).
