# Tasks: issue-707-academy-a4-session-runtime

HOLD. This is a research proposal in `status: proposed`. No task below may start
without an owner GO bound to a fresh content digest. No DevLoop, deploy, flag,
scope, client or account action is authorized by this file. Only #707 work is
listed: shared session domain, web adapter, scope and conflict-contract design
(the design is in `design.md`). MCP session tools, scope step-up, re-consent and
their validation (earlier PR3, PR4 and T15-T22; [AM-5]: was T15-T21) are #746.
Each PR is separate,
default off, in mctlhq/mctl-academy, against main at or after
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Each PR merges only with the tests
listed under it. All tests are proposed, none run; synthetic users and local
PostgreSQL 16 and 17. [AM-8] PR1 and PR2 may each be delivered as several small
pull requests ("Delivery in slices"); a slice merges only with the tests listed
for it there.

## Amendment of 2026-12-05 [AM-10]

Made to close gate 0.1 and to make the text something that can be built
exactly. D1-D13 are unchanged, no test or gate is weakened and no scope is
added. No requirement is weakened, with three exceptions that are put to the
owner: where the pre-answer criterion and "Content change" meet, the text
records the report of a changed item as the one dependency on the key (AM-9;
`design.md`, "Open for the owner", item 7; pending); where the idempotency
criterion and the earlier DDL meet, the criterion now says that a submit key
counts within its session (AM-9; item 12; pending); and the flag-off criterion,
"the same visible result" of clear history, holds whenever the clear completes,
while a lock wait of the clear over 5 s, a row wait of its deletes included, is
a new refusal, 503 `temporarily_unavailable` (AM-9; item 4). Readings of other
earlier sentences are named there too: a blocked session, which the earlier
criterion ends only on an explicit finish or replace, still expires, as D9
expires every idle session; "without a write" of a replayed start speaks of the
start itself and not of its purge, as D9 purges at any start; a submit to an
expired session stores the expiry although a stale version "writes nothing"
(AM-9; item 4); and the gate of task 6, before the flag is enabled "anywhere",
speaks of deployments (AM-9; item 3). Each change is tagged where it occurs, in
all three files:

- AM-1 `academy_session_start` gets `created_at` (tie-break `start_key`) and an
  index that starts with `session_id`. Why: "the oldest resumed receipt" and
  "the 20 most recent resumed starts" had no column to order by, and no index
  served `WHERE session_id`.
- AM-2 An index on `academy_session (user_id)`. Why: the clear, the trigger
  and the account-deletion cascade delete by learner, and the partial unique
  index does not serve them (measured: sequential scans). The purge does not
  delete by learner and is served by the expiry index (`design.md`).
- AM-3 A start on an expired active session persists `finished(expired)` first,
  in the same transaction. Why: the stored `active` row would otherwise be
  handed back or block the new session.
- AM-4 Clear history also takes the user row lock. Why: without it the clear
  deadlocks with account deletion (measured: `40P01`).
- AM-5 `T15-T22` above; a test that names D8; optional `mode` on `get`. Why:
  the two P3 on this proposal from the review of mctl-gitops#3261, three
  points in all. The third P3 of that review is on issue-709 and is not
  handled here.
- AM-6 Rate limit values for `/api/practice-sessions`. Why: task 5 requires a
  limit and no number was given.
- AM-7 The privacy disclosure also names the per-day counter row and the
  stored selected option. Why: the design stores both and the D9 text named
  neither.
- AM-8 Delivery in slices, with the release constraints. Why: the owner asked
  for small pull requests. T14 stays a merge gate of the routes: it is run on
  the head of slice 2a before that slice merges.
- AM-9 Implementation clarifications (`design.md`). Why: readings an
  implementer would otherwise have to choose alone. Those with a visible
  effect are listed for the owner, and where the earlier text leaves a choice
  to be made the options and a recommendation are listed there.
- AM-10 This list and the gate records below.
- AM-11 Corrections of fact: one evidence line reference, the old-image limits
  made precise by measurement, the pin compared with main, and how PRIVACY.md
  reaches the site since release 0.1.130 (task 6, slice 2c, "Rollback").
- AM-12 Checks that tie `finished_at`, `score_correct` and `withdrawn_count` to
  `status='finished'`. Why: the purge reads the first, results report the other
  two as stored and never recompute them, and nothing required any of them.
- AM-13 Lock order: the purge holds the owner's user row before it locks a
  session, a start locks every session row it judges or returns, and the clear
  deletes the sessions before the attempts. Why: otherwise the purge can
  deadlock with an account deletion or with a clear, and can remove a row under
  a start (all measured).
- AM-14 A unique constraint on `academy_session (id, user_id)` with a composite
  foreign key from the receipts, and an index on the day of the quota rows. Why:
  the SQL accepted receipts of two learners for one session, which leaves the
  receipt order without a winner, and the purge's quota selection had no index
  (both measured).

## Gate 0

- [ ] 0.1 Independent re-review of the amended proposal; P1/P2 resolved.
  [AM-10] Record, 2026-12-05. The findings below were open in the text of
  digest `sha256:5fd6054355e1907539a21c27d66eef2ea4b747a5ca172c7be579123963955385`.
  This amendment disposes of them; 0.1 stays open until an independent reviewer
  has reviewed the amended text.
  - P2, agy on mctl-gitops#3253 (head `bfd2bb1`): `academy_session_start` lacks
    an ordering column and a `session_id` index. Fixed by AM-1. AM-2 adds the
    index by learner, found missing by measurement while this finding was
    checked.
  - P2, same review: start does not persist `expired` on an expired active
    practice session. Fixed by AM-3 (rule in `design.md`, criterion in
    `requirements.md`, test line in T1).
  - P3, agy on mctl-gitops#3261 (head `d9d9a7e`), deferred there to this
    revision: `T15-T21` should read `T15-T22`. Fixed by AM-5.
  - P3, second half of the same finding: check the coverage of D8, D12 and D13
    in the tests. Fixed by AM-5: no test named D8 and T2 now asserts it; T8
    already covered D12 and D13 and now names them.
  - P3, same review: optional `mode` on `get`. Fixed by AM-5 (`design.md`,
    "Session operations and conflict contract").
  - Not disposed of here: the third P3 of that review. It is on the tests of
    issue-709 (A6) and belongs to that proposal.
  - Not changed: the P3 of the mctl-gitops#3253 review on JSON Schema types in
    the tool schemas under "Tracked by #746". That section is not A4 work and
    this amendment does not touch it.

  [AM-10] Record of re-review round 1, 2026-12-05. An independent reviewer read
  the amended text at digest
  `sha256:aaa46827ca512b5b2bc3f30edbe15a52e1b41d5e7e20c03256673561e97a3089`
  and reported no P1, one P2 and eight P3. All nine are fixed in this
  revision; none was refuted and nothing was weakened to fix them. 0.1 stays
  open: a verdict on that digest is not a verdict on this revision, so the
  reviewer first confirms the fixes on the new digest.
  - P2: clarification 4 answered `stale_item` where "Content change" answers
    `question_unavailable` (a submit that names an item which the serving
    pod's bundle has changed), and the "item unchanged" check of line 3 could
    never fail. Fixed (AM-9): lines 3 and 4 are one decision with three codes,
    step 7 and "Content change" point to it, T4 names the codes and T7 the
    pod-skew case.
  - P3: `mode` together with `sessionId` was undefined, T1's "by course" was
    ambiguous and no test named `mode`. Fixed (AM-5): `mode` belongs to the
    lookup by `courseId` and is `invalid_input` with `sessionId`; T1 lists the
    cases of get against a mock row.
  - P3: the rate limit had no test, and T14 could not run under it. Fixed
    (AM-6): T11 asserts both limits; T14 keeps the limiter in the path, unable
    to reject, and counts no refused request.
  - P3: T14 had moved from a merge gate to a release gate. Fixed (AM-8): slice
    2a merges only after T14 has passed on its head, a release that contains
    2a waits for 2b, and `design.md`, "Rollout", says the same.
  - P3: the release window from 1a to 1f named no mechanism, reason or effect.
    Fixed (AM-8): all three and the exception path are stated under "Release
    constraints", the wording about 1b and 1c is corrected, and the window is
    listed for the owner.
  - P3: edges of start, clear history, submit and results were undefined.
    Fixed (AM-9): line 4 (another revision of the current item) and lines 12
    to 15 of the clarifications, with test lines in T1, T8 and T9; the visible
    result of the clear is qualified in `requirements.md`.
  - P3: AM-2 listed the purge among the deletes by learner. Fixed (AM-2): the
    purge is removed from that list in both files; what serves it, and what
    was not measured, is stated in `design.md`.
  - P3: three clarifications chose between readings with a visible effect and
    were not shown to the owner. Fixed: "Open for the owner", item 4, names
    them and the readings added in this round.
  - P3: record and test-list inaccuracies. Fixed: the count of P3 from
    mctl-gitops#3261 (above and in AM-5), the reverse order in T9, and the
    contents of slices 1d and 1e with the meaning of "finish" in T3.

  [AM-10] Record of the verification of round 1, 2026-12-05. A second
  independent reader checked the revision at digest
  `sha256:80c5fafa9e4e70b25dc77ee50c4634297446f36d7ce64a0cf7cd9781d8f75f88`:
  the P2 and the eight P3 are resolved, no new P1 or P2. It reported four new
  P3, all fixed in the text that carries this record:
  - a replacing start refused at a cap did not say whether the named session
    ends. Fixed (AM-9, line 12; T8): it stays active and nothing is written.
  - T4 still gave `stale_item` for every pending item that is not current.
    Fixed: T4 follows line 4 (`question_unavailable` for a changed or dropped
    pending item).
  - the release window was said to end at 1f although R1 also needs 1e.
    Fixed (AM-8): it ends when both are merged.
  - the commit message kept the P3 count that round 1 corrected. Fixed in the
    commit message.
  0.1 is ticked only by the review of the published pull request head, and the
  owner approval of 0.2 names the digest computed at the merged revision.

  [AM-10] Record of the review of the published head, 2026-12-05. An independent
  read-only review of the pull request head at digest
  `sha256:645073ecfae9a5d5a1bc3f372ed54562d8c15a4e7e6cd4e8a76c2c58c87e25d7`
  reported eleven findings, three P1 and eight P2, and asked for changes. Each
  was then judged against the earlier approved text, the amended text and the
  code, the lifecycle claims on a local PostgreSQL 17 with the draft migration.
  As judged: no P1, two P2, eight P3 and one refuted. Ten are fixed in this
  revision, two of them leaving choices to the owner; the refuted one is not
  edited. 0.1 stays open: a verdict on that digest is not a verdict on this
  revision.
  - P2, reported P1: a start refused by policy had lost the purge opportunity
    of D9. Fixed (AM-9, line 6; T8): every start that passes input validation
    and is not a replay purges, refused ones included.
  - P2: a release cut under an owner exception could become the A7 rollback
    floor without the new clear. Fixed (AM-8): the floor and R1 need both 1e
    and 1f, also if an interim release is ever approved.
  - P3, reported P1: a stored item whose key alone differs reads as changed
    before an answer. Both rules are in the earlier approved text. No behaviour
    changes; the exception is recorded and put to the owner (AM-9; item 7;
    T12).
  - Refuted, reported P1: a deadlock between the purge and account deletion.
    The foreign key from `academy_session.user_id` deletes the learner's
    sessions before any cascade reaches an item through `attempt_id`. Local
    runs on PostgreSQL 17.12: no error in 18 held interleavings, in 18 with the
    cascade to `attempts` recreated to run later, and in 4 with two sessions;
    the control without that foreign key ended in `40P01` in 3 of 3.
  - P3, reported P2: a start with a `replace` that names an unimplemented mode
    both "ends nothing" and stores an expiry. Fixed (AM-9, line 12; T1): the
    named row is unchanged, and a start that itself asks for such a mode writes
    nothing of a session.
  - P3, reported P2: submit precedence against "writes nothing". Fixed (AM-9;
    T4) for a submit to an expired session; the replay half was refuted, replay
    already comes before the state checks.
  - P3, reported P2: no boundary between input validation and the option check.
    Fixed (AM-9, line 3; T4).
  - P3, reported P2: nothing tied `finished_at` to a finished row. Fixed
    (AM-12; T8, T10). The second half was overstated (the purge's redundant
    condition would only delay such a mock row, and no designed writer makes
    one); the condition is now justified for the practice clock and left to the
    writer of another mode.
  - P3, reported P2: "blocked" overlapped completion, and no slice tested a
    replay after an explicit finish. Fixed (AM-9; AM-8; slices 1d and 1e).
  - P3, reported P2: `attemptedAt` of a changed item. Fixed (AM-9; T7).
  - P3, reported P2: the fixed paths and the boot failure were not shown to the
    owner. Fixed (AM-9): "Open for the owner", items 4, 8 and 9.
  - The judgement also noted twelve related points. Fixed with the findings
    above: a start that asks for `mock_exam`, expiry in the blocked rule,
    skipped items and counts under item 7, the rollback rule against that
    exception, `status` in the changed projections, and the "last PR1 slice"
    wording of "Rollout". Fixed here: the quota delete can deadlock with
    account deletion unless it skips locked rows (line 6, T8); the order of the
    finish checks (line 5, T1); what raises `sessionVersion` (line 17, item 10,
    T1); a missing user row (line 16, T9); no test removed a mock row by clear
    or account deletion (T9). Recorded without a new rule: an old pod's clear
    can deadlock with the purge, which the flag ordering already excludes
    (`design.md`, "Erasure").

  [AM-10] Record of the review of the revision that followed, 2026-12-05. A
  further review of that revision, at digest
  `sha256:3d060043c68b8700b9435297d06702bb3eec54fed9440bca97a7d298a3e87f9e`,
  reported eight findings: no P1, one P2 and seven P3. All eight are fixed in
  the text that carries this record, none was refuted, and no test or gate was
  weakened. 0.1 stays open: a verdict on that digest is not a verdict on this
  text.
  - P2: the filters `remaining`, `mistakes` and `all` were defined nowhere, in
    the earlier approved text either. Fixed (AM-9, line 18; T8; slices 1c and
    1d): the web meanings, as the recommended option of "Open for the owner",
    item 11.
  - P3: rules without a test line (quota rows after a clear, a resumed start
    and `expires_at`, a finish for a gone account, statuses, paths, paging
    bounds, the boot failure). Fixed (AM-9): T8, T9 and T11; the finish case of
    T9 is in slice 1e.
  - P3: answers left to the implementer (`summary`, counts, a reported expiry,
    `get` by course with no session, start input, the order of the session cap
    and the selection, paging, the paths). Fixed (AM-9, lines 2, 15, 19 and 20;
    T1, T7, T8, T11). A size out of bounds and an unknown course or domain are
    refusals after input validation, so such a start still purges (D9).
  - P3: no read consistency rule for `get` and results. Fixed (AM-9, line 21;
    T5), the snapshot that a start returns included.
  - P3: idempotency wording against the design in two cases. Fixed (AM-3, AM-9;
    T1, T3): the expiry rule of a start speaks of a key with no receipt; a
    submit key counts within its session, put to the owner as item 12.
  - P3: slice 1d listed test cases that need `replace`. Fixed (AM-8): the note
    under "Delivery in slices".
  - P3: `score_correct` and `withdrawn_count` were not tied to a finished row.
    Fixed (AM-12; T8, T10; "Open for the owner", item 1).
  - P3: the purge had no time bound of its own. Fixed (AM-9, line 6; T8): local
    timeouts, at most 500 quota rows at a time, and the response waits for it.

  [AM-10] Record of the reviews of the head published after that revision,
  2026-12-06, at digest
  `sha256:d83148ad6e0d60e0d3c568dd9d2c6dc09474725dc2e9b4bd7e1b7fbe11f6c15a`.
  The Claude review of the pull request approved it with no finding. agy on
  mctl-gitops#3267 reported one P3. A second independent review (Codex) asked
  for changes with two P1 and eight P2; each was judged against the approved
  text, the amended text and, for locking, a local PostgreSQL: no P1, four P2,
  six P3, none refuted. A further internal review reported no P1 or P2 and nine
  P3. All of these are fixed in the text that carries this record; one stated
  mechanism is refuted. No test or gate was weakened. 0.1 stays open: a verdict
  on that digest is not a verdict on this text.
  - P2, reported P1: the purge can deadlock with account deletion through the
    cascade to the receipts. Real whenever that cascade runs before the cascade
    to the sessions, which depends on trigger names and so on object ids.
    Fixed (AM-13, line 6; T9). The refutation in the record of the first
    published head, "a deadlock between the purge and account deletion", had
    recreated only the cascade to `attempts` to run later and kept the cascade
    to the receipts behind that to the sessions; for the other order it was
    wrong.
  - P2, reported P1: not purging on a replayed start narrowed D9, "at any
    start". Fixed: a replayed start and a refused one purge, apart from the
    start's own transaction; the replayed session is left to a later start
    (AM-9, line 6; T3, T8).
  - P2: a start left an expired row unlocked between reading and writing it, so
    a purge could remove it. Fixed (AM-13, line 21; T5).
  - P2: a retained key sent with a size out of bounds answered `invalid_input`
    against the idempotency criterion, and a `replace` of a finished session at
    a stale version had two answers. Fixed (AM-9, lines 19 and 12; T1, T8).
  - P3, reported P2: the DDL did not make the receipt order total. Fixed
    (AM-14; T10).
  - P3, reported P2: whether `skip` with `optionId` null is valid. Fixed (AM-9,
    line 3; T4).
  - P3, reported P2: the replayed feedback of a skip against the content table.
    Fixed (AM-9, "Session operations and conflict contract"; T2, T7).
  - P3, reported P2: the 5 s of the clear held per lock wait, and its deletes
    can time out too. Fixed (AM-9, line 14; T9).
  - P3, reported P2: the purge's search for stale quota rows had no index.
    Fixed (AM-14; T10, whose purge assertion the review recorded below moved to
    T8).
  - P3, reported P2: a release with the routes could precede the disclosure.
    Fixed (AM-8): the release that contains 2a waits for 2b and 2c.
  - agy, P3: the cascade to `attempts` was said to run before the cascade to
    the sessions, so that the item lock could deadlock the purge. The mechanism
    is refuted: the nested cascade to the items runs after all four direct
    cascades from `"user"`, in each of the 24 forced orders, and with the SQL's
    own order, `attempts` first, there was no error; the first 18 runs of the
    earlier record had that order too. That the order is no invariant holds, and
    is fixed with the first P2 above.
  - Nine P3 of the internal review, fixed: a test that the clear takes the
    learner lock (T9); the feedback of a skip (T2); the snapshot of a replay on
    an expired session (line 20; T3); the success bodies (T11); further failures
    that are `temporarily_unavailable`, the untyped 429 and the order of the
    request checks, `get` with an unknown `mode`, and the body bound and caching
    header (lines 1, 20 and 22; T1, T5, T11); tests of the D7 defaults and of
    the 20-session bound (T8); the blocked session's expiry named for the owner
    ("Open for the owner", item 4); the release hold of 2a named there
    (item 5); and a lookup by course that finds nothing or a reported expiry
    (line 20).
  - Measured for this record on PostgreSQL 16.16 and 17.12, local containers,
    synthetic rows, throwaway databases, the SQL of `design.md`, "Data model",
    over stub `"user"` and `attempts` tables, with the statements of the purge,
    the start and the clear typed by hand; none of the code exists. The cascade
    orders against the purge: line 6. The clear's delete order against the
    purge: "Erasure". A creating start held before its commit while the clear
    runs, 3 runs each: without the learner lock the clear does not wait and the
    session survives it; with it the clear waits and none survives. The clear's
    lock waits: line 14. The start's row lock: line 21. The purge's two
    selections and the receipt constraint: "Data model".

  [AM-10] Record of the review of the revision that answered those reviews,
  2026-12-06, at digest
  `sha256:b609f16f5ba72e8f6ba1ef47d4a5232a0c9eb028b0fdc3ce70eaccc3d498b7ad`.
  An independent reviewer reported no P1, two P2 and three P3. All five are
  fixed in the text that carries this record; none is refuted and no test or
  gate was weakened. 0.1 stays open: a verdict on that digest is not a verdict
  on this text.
  - P2: T10 asserted the plans of the purge, and one purge, in slices that have
    no purge. Fixed (AM-14): T10 keeps the refusals of the migration; the plan
    check, the purge of the stale rows and the dropped-index control are in T8,
    slice 1e.
  - P2: "merging PRIVACY.md publishes it" and "2c needs no code" no longer held
    on mctl-academy main, where since release 0.1.130 the site serves the policy
    from a module generated from the file. Fixed (AM-11; AM-7; AM-8): the
    evidence row and the comparison with main, task 6, slice 2c, the release
    constraint, "Rollback", `design.md`, "Rollout", and "Open for the owner",
    item 3.
  - P3: which side fails in the reverted control of the clear against a purge
    depends on timing. Fixed (AM-13; T9; "Erasure").
  - P3: the slice note could put a reverted control of T9 in a slice without its
    case. Fixed (AM-8).
  - P3: parts of the rule of which requests purge had no test. Fixed (AM-9; T8,
    T11; line 6 names a body over the bound). T8 also asserts what a purge keeps.
  - Found while these were measured, and fixed: the reverted control of the
    clear against account deletion shows nothing unless the cascade to
    `attempts` fires ahead of those to the sessions and to the receipts (T9;
    "Erasure"); and the held start of T5 has to be released within its lock
    timeout.
  - Measured for this record on PostgreSQL 16.16 and 17.12, local containers,
    synthetic rows, throwaway databases, the SQL of `design.md`, "Data model",
    over stub tables, statements typed by hand. New: the clear against a purge
    by release delay and against account deletion by cascade order
    ("Erasure"), and the plans that T8 asserts, on 100,100 and 1,020,100 quota
    rows and 100,000 sessions. Repeated: the purge against account deletion in
    all 24 cascade orders, with the counts of line 6 on both versions except
    that no run failed on both sides; a creating start against the clear; the
    start's row lock; the clear's lock waits; the refusals of AM-12 and AM-14;
    and that the cascade to the items runs after the four cascades from
    `"user"` in every order. The reverted control of the account deletion
    against the purge, receipts first, also ends in an error when the purge goes
    on 1.5 or 3 s late: `55P03` on the purge.

  [AM-10] Record of the reviews of the head published after that revision,
  2026-12-06, at digest
  `sha256:0cff6356311dff54bb010fad51da91fe5f40ce5add6e60d64021d85923aaa637`.
  The Claude review of the pull request approved it with no finding and agy
  reported none. An internal review approved it with four P3. A third
  independent review (Codex) asked for changes with six findings reported as
  P2; each was judged against the approved text, the amended text and, for the
  database claims, a local PostgreSQL: no P1, one P2 and five P3, none refuted.
  All ten are fixed in the text that carries this record, and no test or gate is
  weakened. 0.1 stays open: a verdict on that digest is not a verdict on this
  text.
  - P2: an expiry stored late had no finish time and no scoring basis. Fixed
    (AM-9, line 23; T1, T8): both are those of the write that stores it, and the
    finish time is put to the owner as a choice ("Open for the owner", item 13;
    pending).
  - P3, reported P2: the second kind of purgeable session could be read to take
    in a session finished for another reason, whose `finished_at` can be later
    than its `expires_at`. Fixed (AM-9, line 6; T8): the two kinds do not
    overlap.
  - P3, reported P2: the criterion said that the purge passes over a learner
    whose user row is held for deletion, while the quota sweep is not tied to
    that row. Fixed (AM-13): the criterion speaks of the sessions, and line 6
    says what the quota sweep does; T9.
  - P3, reported P2: the expiry that a refused start keeps was promised also for
    a start whose transaction aborts. Fixed (AM-3, AM-9; T6): the criterion
    speaks of a refusal by a later check.
  - P3, reported P2: a retained key sent with `mode` `mock_exam` and `size` 51
    had two errors. Fixed (AM-9; T8): the criteria say that the checks before
    the receipt answer first.
  - P3, reported P2: "enabled anywhere" in task 6 forbade the flag in the test
    processes that the merge gates of slice 2a need. Fixed (AM-9; task 6; "Open
    for the owner", item 3): the gate speaks of deployments, previews included.
  - Four P3 of the internal review, fixed: tests of a valid `replace` that is
    then refused (T8) and of a replayed start whose session a purge holds (T5);
    the control of the account deletion against the purge is issued without the
    route's conflict retry (T9); the new refusal of the flag-off clear is named
    at the head of this amendment; and values written in the test for the two
    revisions (T7), with assertions of the 401 and 403 bodies and of the learner
    limit before input validation (T11).
  - Found by the sweeps for the same classes, fixed: criteria on `get`, results,
    a stale version and a repeated key did not say that an earlier check answers
    first (AM-9); and test lines were missing for the action and start hashes
    (T3), a refused start with an unlisted domain or an out-of-bounds size over
    an expired row and the version after a completing answer (T1), a skip moving
    `expires_at` and an active session returned whatever the start names (T8), a
    quota sweep during an account deletion (T9) and a cursor past the last item
    (T11).
  - Measured for this record on PostgreSQL 16.16 and 17.12, local containers,
    synthetic rows, throwaway databases, the SQL of `design.md`, "Data model",
    over stub tables, statements typed by hand. The two kinds of purgeable
    session and the plan of the owner reading: line 6; the tables accept a
    `finished_at` later than `expires_at` written after an expiry check that
    passed. The quota sweep against an account deletion: line 6. The quota
    delete without `SKIP LOCKED` against two stale rows of one learner: `40P01`
    on the deletion in 3 of 3 held runs on each version, none with it. A
    replayed start behind a purge that holds its session, 3 runs on each: the
    receipt read without a lock is there, the row lock waits and finds no row,
    the receipt is gone and its key can be written again. A transaction that
    stored an expiry and then met `57014` keeps nothing. The reverted control of
    the account deletion against a purge that holds its rows, receipts cascade
    first, 3 held runs with and 3 without a retry on each: without it the
    deletion fails with `40P01`; with one retry, as the route has, the retry
    succeeds, the purge does too and nothing is left.
- [ ] 0.2 Owner approval bound to a fresh content digest. (A2, #705, is closed;
  D1-D13 are recorded in `design.md`.)
  [AM-10] Record, 2026-12-05. The owner GO recorded on mctl-academy#707
  (https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7444604462)
  was bound to digest
  `sha256:5fd6054355e1907539a21c27d66eef2ea4b747a5ca172c7be579123963955385`.
  This amendment changes the three files, so that GO does not carry over. 0.2
  needs a new approval bound to the digest of the amended, re-reviewed text;
  what the owner approves with it is listed in `design.md`, "Open for the
  owner".
- [x] 0.3 Local spike before PR1: old image booting with a newer migration. A
  failed spike returns the design to review.
  [AM-10] Record, 2026-12-05: pass on PostgreSQL 17.11 and on 16.16. Local
  containers, synthetic data and secrets, no production access.
  - Image:
    `ghcr.io/mctlhq/mctl-academy@sha256:27dd6501ae32bcb1122000ffc73a8c474c7a7aee6d256c9dcd0d55da9a8d1412`
    (release 0.1.129, [AM-11] the image production ran on 2026-12-05), started
    by digest, not rebuilt, with `NODE_ENV=production`, PostgreSQL with SSL and
    the role `academy_readonly` created first. Its migration runner is
    node-pg-migrate 9.0.1.
  - Migration: a draft typed from `design.md`, "Data model", with AM-1 and
    AM-2 (file sha256
    `b7226f016c5e84c7fac9b49304ec922f65d164e3233b0b93aa5d185eda16cb0a`). The
    shipping migration does not exist; the trigger body and the object names
    are the draft's own. The result is bound to that draft, and T10 repeats the
    old-image part on the shipping migration. [AM-12] The draft predates the
    checks of AM-12.
  - Sequence: the image migrates an empty database (13 rows recorded); the
    draft is applied with the runner copied out of the image (14 rows); the
    image boots on that database; schema and `pgmigrations` are read again.
  - Seen on both versions: the log has `No migrations to run!` and
    `[db] Migrations applied successfully.`, no `[boot] Fatal` and no memory
    fallback; `/readyz` answers 200 with `"db":"postgres"`; `pgmigrations` is
    identical before and after (14 rows); the schema is identical before and
    after (a catalog query and `pg_dump -s`); the flags-off route surface is
    identical to the 13-migration baseline.
  - Negative control, both versions: with one recorded row renamed the image
    exits 1 with `[boot] Fatal: [db] Migration failed in production`, `/readyz`
    is unreachable and nothing changes. So each pass criterion was seen in both
    states. With `NODE_ENV=development` the same broken database gives a memory
    fallback and `/readyz` 200 with `"db":"memory"`, which is why a running
    process alone is not a pass.
  - Measured on the draft (timings are indicative: small local databases, the
    image under emulation):
    - `up` holds `ShareRowExclusiveLock` on `attempts` and `"user"` until
      commit and locks no other existing table. Reads and sign-in go on;
      answers, clear history, profile updates and account deletion wait. The
      runner call took 41 to 101 ms. Behind an open writer it gives up after
      about 5 s (`55P03`) with nothing recorded, and the next `up` succeeds.
    - `down` restores the 13-migration schema exactly and leaves `attempts`
      rows unchanged, but holds `AccessExclusiveLock` on `attempts` and
      `"user"`, and cannot be run from the old image.
    - The old image's clear on the new schema: see `design.md`, "Erasure"
      (AM-11). Its account deletion removes sessions, items, receipts and
      quota rows.
    - Clear against account deletion, with and without the user row lock: see
      `design.md`, "Erasure" (AM-4).
    - The two added indexes and the receipt order: see `design.md`, "Data
      model" (AM-1, AM-2).
  - Not run: the sequence with a new image (none exists; the new side was the
    image's own runner with a 14-file directory); old and new pods on one
    database (needs the new clear and submit); production conditions (real
    data volume, replication, the real role and its connection limit,
    production's own `pgmigrations` rows); the deadlock with the cascade order
    reversed, and how often it occurs without the held interleaving; native
    amd64 timing.

## PR1: schema, domain, erasure (release R1, all off)

- [ ] 1. Additive migration (four tables, indexes, trigger) with `down`.
  [AM-1], [AM-2] The indexes are the two of the earlier text plus
  `academy_session_user` and `academy_session_start_session`, and
  `academy_session_start` carries `created_at` (`design.md`, "Data model").
  [AM-12] `academy_session` carries the three checks that tie `finished_at`,
  `score_correct` and `withdrawn_count` to `status='finished'`.
  [AM-14] And `academy_session_quota_day`, `UNIQUE (id, user_id)` on
  `academy_session` and the composite foreign key of the receipts to it.
- [ ] 2. `question-bank.mjs` with manifest check, public revision, keyed MAC.
- [ ] 3. `policy.mjs`, `store.mjs`, `service.mjs`: state machine, transaction and
  lock order, error mapping, idempotency, projections, per-channel caps (D7,
  D12), optional domain (D13), purge, stored score.
  [AM-9] Filters, start checks, what `get` and results return, one state per
  read, what a late expiry records and the bounds of the purge: `design.md`,
  "Implementation clarifications", lines 6 and 18 to 23. [AM-13] The order of
  the purge's locks and the row locks of a start: lines 6 and 21.
- [ ] 4. `deleteUserAttempts`: learner lock, sessions and attempts, one
  transaction. [AM-4] After the learner lock it takes the user row lock
  (`design.md`, "Erasure"). [AM-13] It deletes the sessions before the
  attempts.
- Tests (service level):
  - T1 state machine: transitions, terminal finished, `mock_exam` refused,
    expiry derived then persisted, blocked all-withdrawn state and both exits,
    replace needs id and version. With a seeded mock row: get by id and course,
    submit, finish and results answer `mode_not_available` with no content and
    no write, and the purge keeps it while unfinished.
    [AM-3] Start on an expired active session, without `replace`: the old row
    becomes `finished` with reason `expired` and its stored score, the answer
    is a new session, exactly one active row remains for the learner, course
    and mode, and no unique-index error is returned.
    [AM-9] The same start refused afterwards (at a daily cap, with no eligible
    question, with a domain that the course does not list, or with a `replace`
    that names the expired session, which answers `session_finished`): the old
    row is stored `finished` with reason `expired` and no session is created.
    The same start refused before the session is read, with `size` 51 under a
    fresh key, answers `invalid_input` and leaves the row stored `active` at its
    version (line 13).
    [AM-9] An expiry stored late (line 23): over a session whose `expires_at`
    is days in the past and one of whose pending items the serving bundle has
    since removed, a start stores as `finished_at` the time of its own write,
    later than `expires_at`, and `score_denominator` and `withdrawn_count` as
    the serving bundle gives them ("Open for the owner", item 13; pending).
    [AM-5] Get against the seeded mock row, case by case: by `sessionId` it
    answers `mode_not_available`; by `courseId` with `mode` `mock_exam` it
    answers `mode_not_available` with and without the row; by `courseId`
    without `mode` it answers exactly as it does without the row, so the row
    is neither selected nor disclosed. `mode` sent with `sessionId` is
    `invalid_input`.
    [AM-9] A `replace` that names the mock row answers `mode_not_available`,
    leaves that row unchanged and replaces no session; with an expired active
    practice session of the same course present, that one is stored `finished`
    with reason `expired` and its score and no session is created. A start with
    `mode` `mock_exam` over a seeded active mock row past `expires_at` answers
    `mode_not_available` with no content and leaves the row unchanged, and so
    does one whose key and hash match a seeded receipt of that row, as does a
    submit whose key and hash match a seeded item of it (line 3). The other
    `replace` errors are as in `design.md`, "Implementation clarifications",
    line 12.
    [AM-9] Finish on an expired, still `active` practice session answers
    `session_finished` with the snapshot, at the stored version and at a stale
    one, and stores `finished` with reason `expired` and its score (line 5).
    [AM-9] `sessionVersion` is one higher after a finish, on the replaced
    session after a replace and after a stored expiry, and one higher, not two,
    after the answer or skip that completes the session; a read that only
    reports an expiry shows the stored version (line 17; "Open for the owner",
    item 10).
    [AM-9] A start that reuses a key with another payload over an expired, still
    `active` session answers `idempotency_conflict` and writes nothing of a
    session: the row stays stored `active` at its version.
    [AM-9] A `get` by course with no stored `active` session answers
    `not_found`, also when a finished one exists. On an expired, still `active`
    session `get`, by id and by course, and results report `finished` with
    reason `expired`, no current item, the stored version and counts as the
    serving bundle gives them, results with null `finishedAt` and `score`, and
    nothing is written (line 20).
    [AM-9] A start whose `replace` names a finished session of its course answers
    `session_finished` with the snapshot, at that session's version and at a
    stale one, and creates nothing. A `get` by course with a `mode` that is
    neither `practice` nor `mock_exam` answers `invalid_input`.
  - T2 first answer writes one attempt; skip none; no UPDATE of attempts.
    [AM-5] The feedback of that first answer carries the explanations of all
    four options (D8); the feedback of a skip carries none.
    [AM-9] The feedback of a skip, first and replayed, has exactly the keys
    `position`, `questionId` and `status`, with `status` `skipped` and no
    `attemptedAt`.
  - T3 replay: submit and start (new and resumed) return the recorded result
    with zero writes, also after advance or finish; changed payload conflicts.
    [AM-9] The writes counted are those of the replaying request itself: the
    purge of a replayed start, from 1e, writes nothing to the session that it
    replayed (T8). A replayed submit and a replayed start of a session that is
    stored `active` past `expires_at` return the snapshot as `get` reports it,
    finished as expired with no current item, and write nothing to it. A replayed
    start returns the recorded `resumed`.
    Resumed receipts never exceed 20 per session; the creating one survives.
    [AM-1] The receipt dropped is the oldest by `(created_at, start_key)`, also
    when two receipts share a timestamp, and its key is then treated as new.
    Feedback `attemptedAt` equals the string `GET /api/attempts` returns.
    [AM-9] "Finish" includes an explicit finish, and the same holds after a
    replace, for the replacing start too ("Delivery in slices").
    [AM-9] A submit key counts within its session (line 3): the key of an
    accepted submit, sent for another session of the learner, in 1e also the
    successor after a replace, is judged as a new submit.
    [AM-9] For a submit and for a start written in the test, the stored
    `action_hash` and `start_hash` are the values written there (line 10).
  - T4 stale version or card: conflict with snapshot, no write.
    [AM-9] By code (`design.md`, "Implementation clarifications", line 4):
    `version_conflict` for a stale version; `item_already_answered` for an
    answered item; `question_unavailable` for a pending item that the serving
    bundle has changed or dropped (T7); `stale_item` for a skipped item, for a
    pending item that is unchanged but not the current one, for a question
    that is not an item of the session, and for the current item sent with
    another `questionRevision`.
    [AM-9] A submit with a fresh key to an expired session, at the stored
    version and at a stale one: `session_finished` with the snapshot, the
    session stored `finished` with reason `expired` and its score, no attempt
    and no item change. A replay of a submit accepted before the expiry returns
    the recorded result with zero writes.
    [AM-9] `answer` without `optionId` or with it null, and `skip` with a
    non-null one, are `invalid_input`. A `skip` without `optionId` and one with
    `optionId` null are one payload: either replays the other under the same
    key. At the stored version, `answer` with an option id that the
    item does not have is `stale_item` for a skipped item and `unknown_option`
    for the current item. None of these writes.
  - T5 held locks: two answers, double start, finish against submit, 50 parallel
    calls with pools 6+4; `55P03`, `57014` give `temporarily_unavailable`.
    [AM-9] One state per read (line 21): a `get` held between its reads, if it
    makes more than one, while the last answer of the session commits returns a
    wholly old or a wholly new snapshot, and so does a results page. A replayed
    start of a purgeable session, held before it reads the items while another
    start purges, answers in full. Shown to fail with the reads split over two
    `READ COMMITTED` statements, and with the row lock of the replayed start
    removed.
    [AM-13] Row locks of a start (line 21): a start held between reading the
    learner's stored-active row, more than 90 days past `expires_at`, and storing
    its expiry, while another learner's start purges: the row is still there
    until the held start commits. With the purge holding the row first, and
    released within the start's lock timeout of 1 s, the start waits and then
    goes on as with no active session, and a start whose `replace` names that row
    answers `not_found`. A replayed start whose receipt's session the purge of
    another start holds first, released in the same way, answers as a new start
    (line 21): with no other active session of the course it creates one,
    answers `resumed` false and records a receipt of its key for it, and it
    answers neither `not_found` nor 500. Shown to fail with the start's row lock
    removed.
    [AM-9] A wait for a pool connection past its timeout, a `40P01` or `40001`
    that recurs after the one retry, and a lost connection answer
    `temporarily_unavailable` (line 22).
  - T6 fault after attempt insert leaves no row and no version change.
    [AM-9] A start over an expired, still `active` session, not yet purgeable,
    whose transaction fails with `57014` or `55P03` after the expiry was written
    answers `temporarily_unavailable`; the row is still stored `active` at its
    version, and no session, receipt or quota count is written (line 13).
  - T7 content change: answered, pending and skipped items, revised, key-only
    changed and removed, in active, finished and expired sessions; stored score
    unchanged; two bundles alternating; content restored.
    [AM-9] Pod skew on submit: at a matching version, a submit that names a
    pending item which the serving bundle has revised, changed in the key
    only, or removed answers `question_unavailable` with a snapshot whose
    current item is the next available one (or null and `blocked`), and writes
    nothing; the same submit against the unchanged bundle is accepted.
    [AM-9] For a changed or gone item, replay and results carry exactly the
    fields of the "Changed or gone" column of `design.md`, "Content change",
    asserted as the whole key set (answered: `position`, `questionId`,
    `selectedOptionId`, `correct`, `attemptedAt`, `contentChanged`; skipped:
    `position`, `questionId`, `status`, `contentChanged`), for the replayed
    feedback of a skip too.
    [AM-9] After a session is stored finished, a change of the serving bundle
    leaves the `score`, the `finishedAt` and the `counts` of its summary as they
    were (line 20).
    [AM-9] Bank part: for a question and a secret written in the test,
    `questionRevision` and `content_mac` are the values written there, so that a
    change of the HKDF parameters, of the info string or of the canonical form
    fails (line 10).
  - T8 eligibility: no non-published question selected, domain filter honoured;
    caps per channel and purge, including another learner's expired session.
    [AM-5] The domain filter is D13 and the caps per channel are D7 and D12;
    T8 covered them and now names them.
    [AM-9] A session has min(requested, eligible) items; at a daily cap the
    start is refused, never shortened; a replacing start counts as a new
    session, and one refused at a cap leaves the named session active at its
    version with no write (`design.md`, "Implementation clarifications",
    line 12). So does a `replace` that passes its checks and is then refused
    with a domain that the course does not list or a course that the catalogue
    no longer lists (`invalid_input`), or with nothing selected (filter
    `mistakes` with no incorrect latest attempt, `no_eligible_questions`): no
    session is marked `replaced` and none is created.
    [AM-9] The purge runs after a resumed, a refused and a replayed start too.
    Each tried alone, another learner's session that expired more than 90 days
    ago is gone after: a resumed start; a replayed start; a start refused at a
    daily cap, with no eligible question, with a refused `replace`, with
    `idempotency_conflict`, with `mode_not_available` for its own mode
    `mock_exam`, with `session_busy`, or with `not_found` for an account that is
    gone; and a start that answers `temporarily_unavailable` after its own
    transaction rolled back. A session that finished or expired 89 days ago and
    a quota row of two UTC days ago are kept. [AM-9] The two kinds of line 6 do
    not overlap: a seeded session `finished(replaced)` 89 days ago whose
    `expires_at` is 91 days old is kept, and one stored `finished(expired)`
    today whose `expires_at` is more than 90 days old is removed. A replayed
    start whose own session
    is purgeable leaves that session unchanged, and the next start that does not
    replay it removes it (line 6). With one stale quota row held locked by
    another transaction, the purge deletes the other stale quota rows without
    waiting for it. Of 21 purgeable sessions one purge removes 20 and the next
    the last one.
    [AM-9] A start with `size` and `filter` omitted creates a session of
    min(10, selected) items of filter `remaining` (D7). Under a fresh key `size`
    51 answers `invalid_input`; under a key that has a receipt it answers
    `idempotency_conflict` (line 19). With `mode` `mock_exam` as well, each of
    the two keys answers `mode_not_available`.
    [AM-12] A session of each finish reason A4 writes has `finished_at`,
    `score_correct`, `score_denominator` and `withdrawn_count`, with the values
    of the write that finished it (for an expiry, line 23), and is purged once
    line 6 makes it purgeable.
    [AM-9] Filters (line 18), each through a start over questions that the
    learner never attempted, answered correctly, answered incorrectly, answered
    incorrectly and then correctly, and correctly and then incorrectly, with one
    pair of equal `attempted_at` that the greater `id` decides: `all` takes
    every one; `remaining` those never attempted or with an incorrect latest
    attempt; `mistakes` those with an incorrect latest attempt; questions never
    attempted come first. `mistakes` with no incorrect latest attempt answers
    `no_eligible_questions` and creates nothing.
    [AM-9] A resumed start leaves `expires_at` and `sessionVersion` unchanged,
    while an accepted answer and an accepted skip each move `expires_at` (lines
    8 and 17).
    [AM-9] Start checks (line 19): a shape violation answers `invalid_input` and
    does not purge; under a key with no receipt `size` 0 and 51, an unknown
    `courseId` and a domain that the course does not list answer
    `invalid_input`, create nothing and still purge;
    a listed course with nothing to select answers `no_eligible_questions`, and
    at the daily session cap `daily_limit_reached`; an active session of a
    course that the catalogue no longer lists is returned, and without `replace`
    an active session is returned also when the start names another filter,
    domain or in-bounds size.
    [AM-9] Purge bounds (line 6): with an item row of a purgeable session held
    locked by another transaction, a start answers as it does without the hold,
    within 5 s, and that purge removes nothing; after the release the next start
    removes the session. Of 501 stale quota rows one purge removes 500 and the
    next the last one. The held case is shown to fail with the local timeouts of
    the purge removed.
    [AM-14] Purge plans, on the shipping migration: with 100,000 current and 100
    stale quota rows, and 100,000 sessions of which a few are purgeable, after
    `ANALYZE`, the plans of the statements by which the purge reads the owners
    and selects the quota rows use `academy_session_expiry` and
    `academy_session_quota_day`, and one purge removes the 100 stale rows under
    its timeouts. The plan check is shown to fail with the latter index dropped.
  - T9 erasure: clear removes sessions and receipts, delayed retry creates no
    attempt, account deletion cascades against a concurrent submit.
    [AM-4] Clear against account deletion, held so that the deletion starts
    between the two deletes of the clear: neither fails and nothing of the
    learner is left. Reverted control: with the user row lock removed the same
    interleaving must end in a deadlock error (`40P01`) on one of the two
    connections; which one is not fixed.
    [AM-13] The case and its control run with the cascade from `"user"` to
    `attempts` ahead of those to the sessions and to the receipts, the order
    read back from `pg_trigger`: with another order the control shows no error
    (`design.md`, "Erasure").
    [AM-9] So that the error is seen, the control issues the account deletion
    without the route's conflict retry, and the clear is not retried.
    [AM-4] Reverse order, held so that the account deletion runs first: the
    clear waits for it, then finds no user row, deletes nothing and answers as
    a completed clear does.
    [AM-9] A clear that waits more than 5 s for the learner lock, for the user
    row, or in a delete for a held attempt row, each tried alone, deletes nothing
    and answers `temporarily_unavailable` (line 14).
    [AM-9] A creating start held before its commit while the clear runs: once
    both have ended no session of the learner is left. Reverted control: with the
    clear's learner lock removed the same interleaving leaves that session.
    [AM-13] Account deletion against the purge, with the cascade from `"user"` to
    the receipts recreated to run before that to the sessions (the order is read
    back from `pg_trigger`): a purge that holds a purgeable session of the
    learner, with its receipt, when the deletion starts, and a deletion held
    before its cascade to the sessions when a purge starts: neither fails and
    nothing of the learner is left. Reverted control: with the purge's user row step removed, each
    interleaving ends in an error (`40P01` or `55P03`) on one of the two.
    [AM-9] This control too issues the account deletion without the route's
    conflict retry: the retry repeats a deadlocked deletion once the purge has
    gone on, and no error is left to see.
    [AM-13] A purge that finds a stale quota row of a learner, run while a
    deletion of that learner is held before its cascade to the quota rows:
    neither fails and nothing of the learner is left (line 6).
    [AM-13] Clear against a purge that holds a purgeable session of the learner
    with an answered item, released within the clear's lock timeout of 5 s:
    neither fails. Reverted control: with the clear deleting the attempts first,
    the same interleaving ends in an error (`40P01` or `55P03`) on one of the
    two; which one depends on when the purge goes on (`design.md`, "Erasure").
    [AM-13] In every case against a purge the test reads the purge's own error,
    which a start logs and swallows (line 6): a start that succeeded does not
    show that its purge did.
    [AM-9] A clear and an account deletion each remove a seeded `mock_exam` row
    that holds a selected option and no attempt, of a learner who has no
    attempt at all. With an account deletion first, a start, a submit and a
    finish held behind it find no user row, answer `not_found` and write nothing
    of the request ("Delivery in slices" says where the finish case runs).
    [AM-9] The new clear leaves the learner's quota rows unchanged (line 7), so
    the caps of the day still bind after it.
  - T10 migration up, down, up; attempts unchanged; bounded lock wait; old image
    on new schema, asserting both what the trigger erases and what survives
    (skip-only sessions). [AM-11] Measured precision: a skip-only session
    survives an old image's clear only when that clear deleted no attempt of
    the learner; T10 asserts both cases, and that quota rows survive it.
    [AM-12] The shipping migration refuses a finished row without
    `finished_at`, `score_correct` or `withdrawn_count`, and an unfinished row
    that holds one of them, each tried alone.
    [AM-14] It refuses a receipt whose `user_id` is not the owner of its
    session. What the purge makes of the new index on the quota rows is
    asserted by T8, which has a purge.

## PR2: web adapter (flag `ACADEMY_SESSIONS`, release R2)

- [ ] 5. `/api/practice-sessions`: start (with replace), get, submit, finish,
  results; same-origin writes; rate limit; 409 conflict body.
  [AM-6] The rate limit is 600 requests a minute per client address and 60 a
  minute per signed-in learner, counted over the five routes together; no
  existing limit changes. The owner approves the two values with the digest.
  [AM-9] Statuses, paths, check order, body bound and caching header:
  `design.md`, "Implementation clarifications"; success bodies: "Session
  operations and conflict contract".
- [ ] 6. PRIVACY.md (D9): practice sessions stored on the server, expiry after
  30 idle days, purge 90 days after finish or expiry, opportunistically at a
  start, with no guaranteed deletion deadline. Verify the published text before
  `ACADEMY_SESSIONS` is enabled anywhere; no enablement without it.
  [AM-9] "Anywhere" is every deployment of the service, previews included. A
  process that a test or the bench starts on a developer or CI machine, with a
  throwaway database and synthetic data only, is none: T11 to T14 run with the
  flag on there (`design.md`, "Open for the owner", item 3).
  [AM-7] The text also names the per-day counter row (learner, UTC day,
  channel, two counts), which "Clear history" does not remove and which is
  purged once older than two days or with the account, and the selected option
  stored with each session answer (not stored today). The owner sees the
  wording before this change merges; the merge publishes it in the repository.
  [AM-11] The same change runs `node scripts/build-privacy-page.mjs`, commits
  `client/src/seo/privacyPolicy.mjs` with PRIVACY.md and uses `fix(privacy):`,
  so that a release carries the text to the site's `/privacy` page
  (mctl-academy `CONTRIBUTING.md`, "Workflow"; `tests/privacy-page.test.mjs`
  fails while the two differ). What is verified before the flag is turned on is
  that page, as a release that carries this change and runs on every pod serves
  it.
  [AM-9] "Idle" is worded as the clarifications read it (`design.md`, line 8):
  30 days without an answer or a skip.
- Tests:
  - T11 IDOR: byte-identical `not_found`; no input names a user; CSRF.
    [AM-6] Rate limit, with an injected clock: within one minute the 61st
    request of one learner answers 429 while another learner at the same
    address is still served, and the 601st request from one address answers
    429 whoever sends it; the five routes count into the same two counters;
    the limits of every existing route are unchanged and their tests pass
    unmodified.
    [AM-9] A start refused with 429, 401 or 403, or for a body over 8 KiB, runs
    no purge: after each, tried alone, a seeded purgeable session of another
    learner is still there (line 6).
    [AM-9] Adapter contract (`design.md`, "Implementation clarifications", lines
    1, 2, 9 and 15): the session routes are the five method and path pairs of
    line 2, and no path carries an id; every typed code answers with the status
    of line 1 as `{"error":"<code>"}`, with the snapshot where the contract
    gives one; no web session answers 401 and a cross-origin write 403. Results
    paging: an omitted `cursor` and `limit` act as 0 and 10, positions start at
    0, the cursor is inclusive, `nextCursor` is null after the last item, a
    `cursor` past the last position gives an empty page with a null
    `nextCursor`, and a `cursor` below 0 or a `limit` of 0 or 11 is
    `invalid_input`.
    [AM-9] Each success answers 200 with the keys of "Session operations and
    conflict contract": start `snapshot` and `resumed`, get and finish
    `snapshot`, submit `feedback`, `snapshot` and `replayed`, results
    `summary`, `items` and `nextCursor`; every feedback and item carries
    `position` and `questionId`. Every response carries
    `Cache-Control: no-store`, a body over 8 KiB is `invalid_input`, both limits
    answer the limiter's untyped 429 body, and the checks run in the order of
    line 1, asserted where two apply: over the address limit a request without a
    session is 429, a cross-origin write without one is 403, and a request with
    invalid input from a learner over the learner limit is 429. The 401 and 403
    bodies are those of `/api/attempts` (line 1). With
    `ACADEMY_SESSIONS=on` and a missing or corrupt bundle or a manifest mismatch
    the process exits at boot; with that flag off, and `ACADEMY_MCP`, which
    reads the same files, off too, the same files do not stop the boot and no
    session route is mounted ("Open for the owner", items 8 and 9; pending).
  - T12 key recovery: build two bundles differing only in which option is
    correct, with fixed ids and shuffle; every pre-answer body, header, error and
    log line of every route is byte-identical (session ids and times pinned).
    Must fail if `correct` is added to the public revision or `bank_version` is
    sent.
    [AM-9] Each of the two bundles creates and serves its own sessions. One
    stored session served by another bundle is a content change (T7): there a
    pending or skipped item whose key alone differs answers that session
    byte-identically to a removed one, and two serving bundles whose keys differ
    from the stored one and from each other answer byte-identically.
  - T13 parity: progress equal after session answers; latest-attempt rule with a
    parallel `/api/attempts` write.
  - T14 p95 submit on the stated fixture; record start and get; report statement
    count.
    [AM-6] 15 learners submitting back to back exceed both rate limits, so the
    bench keeps the limiter in the measured path but gives it limits that
    cannot be reached (it takes its limits, clock and store as options); no
    production value changes. Every sample is an accepted submit: a 429, a
    `daily_limit_reached` or any other refusal fails the run and is never
    counted as a fast response.

Each of T3, T7, T9 and T12 is shown to fail with its control reverted.
Existing content evidence, server, client and e2e suites stay required.

## Delivery in slices [AM-8]

PR1 and PR2 stay the units of scope and of release. Each may be delivered as
the small pull requests below; the owner asked for small ones (the GO record
linked under gate 0.2). A slice is default off and merges only with the tests
listed for it. A test listed for several slices is complete in the last of
them, and its reverted-control proof (T3, T7, T12) comes with that slice; each
reverted control of T9 comes in the same slice as its case (note below).

| Slice | Content (task) | Tests | After | Changes production with the flag off |
| --- | --- | --- | --- | --- |
| 1a | migration (1) | T10 | gate 0 | yes: four empty tables and the trigger on `attempts` |
| 1b | `question-bank.mjs` (2) | T7 and T8, bank part | gate 0 | no |
| 1c | `policy.mjs` (3) | T1 transitions; T7 projection table; T8 selection by filter, domain filter, cap arithmetic | 1b | no |
| 1d | `store.mjs`, `service.mjs`: start, get, submit; expiry reported by a read and stored by a start or a submit (3) | T2, T3, T4, T6; T8 caps per channel, filters, start checks and resumed start; T1 mode guard on start, get and submit, start on an expired session, `get` with no active or with an expired session | 1a, 1c | no |
| 1e | finish, results, replace, purge; expiry on those paths (3) | T1 complete, T3 complete, T5, T7 complete, T8 complete; T9, the finish behind an account deletion and account deletion against the purge | 1d | no |
| 1f | `deleteUserAttempts` (4) | T9 apart from those two (its clear against a purge: note below); T10 old-image part again | 1d | yes: the clear-history transaction; same visible result when it completes, 503 on a lock timeout |
| 2a | routes behind `ACADEMY_SESSIONS` (5) | T11, T12, T13; T14 passed on this head, run from the 2b branch | R1 deployed | no |
| 2b | submit latency bench | T14 | 2a | no |
| 2c | PRIVACY.md and the `/privacy` module generated from it (6) | none new; the existing privacy page test stays green | owner has seen the wording | [AM-11] the text is public in the repository at the merge; the site's `/privacy` changes with the next release, whatever the flag |

[AM-9] In 1d the "finish" of T3 is completion by the last answer, which 1d has,
and T3 runs there that far, with its reverted control. 1e adds the replay of a
submit and of a start after an explicit finish and after a replace, the
replacing start included: the recorded result and zero writes. T3 is complete
in 1e, and its reverted control is shown again there.

[AM-8] 1d runs T1 and T8 without what it does not build yet: finish, results,
replace and the purge. Every case that needs one of them comes with 1e, where
both tests are complete. Among them are the refused start that names the expired
session in `replace`, every other case of a `replace`, the one that names the
mock row included, finish on an expired session, results on an expired one, the
version checks after a finish and after a replace, the replacing start at a cap
in T8 and every purge assertion of T8, those of the start checks and the plan
check of AM-14 included. T9 is divided by content, because 1e and 1f may merge
in either order: its finish behind an account deletion and its account deletion
against the purge need no new clear and come with 1e; its clear against a purge
needs both and comes with whichever of 1e and 1f merges later; everything else
comes with 1f. Each reverted control comes in the same slice as its case: that
of the account deletion against the purge with 1e, that of the clear against a
purge with the later of 1e and 1f, and the others with 1f.

Release constraints:

- No release of mctl-academy is cut between the merge of the first PR1 slice
  that changes production behaviour (1a, the migration) and the point where
  both 1e (finish, results and purge) and 1f (the clear-history transaction)
  are merged, in whichever order they land, also not for unrelated commits.
  R1 is the first release that contains both 1e and 1f, and with them 1a and
  1d; unless an exception below is taken, it is also the first that contains
  1a. Slices 1b and 1c change nothing in production and may merge, and be
  released, before 1a.
  - How it is held: a release is cut by merging the release pull request that
    release-please keeps open. While 1a is merged and 1e or 1f is not, that
    pull request is not merged, and whoever merges it checks this first. Nothing
    enforces it automatically.
  - What it costs: the window binds every release of the repository, not only
    A4's. Content releases, fixes and other work wait until 1e and 1f are
    merged. To
    keep the window short, 1a should merge only when 1d, 1e and 1f are ready
    for review; they can be built on the 1a branch before it merges.
  - Why: R1 is meant to reach production as one change, with one rollout
    check and one rollback point. It is not that the state in between is
    known to be unsafe: a release with 1a and without 1f is the old clear on
    the new schema, which gate 0.3 measured and T10 asserts, and no session
    row can exist while no route does.
  - Exceptions: none stands. A release inside the window, for example for an
    urgent fix, is an owner decision. It carries the migration, so it needs
    the rollout check of R1 (the old image on the new schema, the bounded
    lock wait). It is not R1, also when it already holds one of 1e and 1f: it
    is never the floor for later mock rows and never the R1 that slice 2a
    waits for. Each of those two is the first release that contains both 1e
    and 1f. `ACADEMY_SESSIONS` stays off until every pod runs a release with
    1f.
- "Required before PR1 merges (for A7 rollback)" in `design.md` is met only
  once slices 1e (finish, results and purge) and 1f (the new clear, which
  deletes mock rows too) are both merged. R1 is not cut before that. The
  rollback floor for later mock rows is the first release that contains both,
  also if an interim release is ever approved.
- As before, the routes are neither merged nor released without the tests
  listed under PR2, T11 to T14. Slice 2a merges only after T14 has been run on
  its head and has passed: the bench of 2b is built on the 2a branch, as a
  stacked pull request, and its numbers are recorded in 2a. A release that
  contains 2a is R2, whoever cuts it and for whatever commit; none is cut
  until 2b and 2c are merged too, held in the way described above, so that R2
  carries the disclosure of task 6 with the routes of task 5. [AM-11] 2c changes
  no behaviour of the application: it is PRIVACY.md with the regenerated
  `client/src/seo/privacyPolicy.mjs`, under `fix(privacy):`, a commit type that
  cuts a release. It may merge before 2a, once the owner has seen the wording; a
  release cut between the two then shows the new text on `/privacy` while no
  session route exists, as PRIVACY.md in the repository does from the merge.
  Before `ACADEMY_SESSIONS` is turned on, every pod runs a release that carries
  2c and its `/privacy` page has been read (task 6).

## Rollback

Turn `ACADEMY_SESSIONS` off and wait for all pods, then roll the image if needed.
Keep the tables; run `down` only on an owner decision. No attempt row is deleted
by rollback.
[AM-11] With the flag off no start runs, so nothing purges the stored rows. An
image from 0.1.130 on that is older than the first release that carries slice 2c
also serves the previous privacy policy at `/privacy`, which does not name
stored sessions, while those rows remain; PRIVACY.md in the repository, which an
earlier image links to, keeps the new text.
