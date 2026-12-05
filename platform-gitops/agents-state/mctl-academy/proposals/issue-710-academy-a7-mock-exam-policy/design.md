# Design: issue-710-academy-a7-mock-exam-policy

Pinned: mctl-academy `5dc6c7807bdae8be9054507ffdf09810a4816e06`. "A4" means the
`issue-707` proposal; its module, tables, locks, revisions, projections and
errors apply unless listed here. Nothing here is built or tested.

## Availability today

Eligible bank from a local run of `scripts/build-content-bundle.mjs` at the
pinned SHA (315 questions). Overlap is the expected number of questions two
independent mocks share (sum of quota squared over domain bank).

| Course | Bank / mock | Mock | Expected overlap |
| --- | --- | --- | --- |
| agentic-ai-builder | 91 / 30 | available | 10.3 |
| agentic-web-search | 53 / 20 | available | 8.2 |
| ai-cloudops-engineer | 37 / 30 | available, tightest domain 9 for 8 | 24.4 |
| ai-leader | 39 / 30 | available, tightest 13 for 12 | 23.6 |
| physical-ai | 45 / 30 | available | 21.0 |
| ai-infrastructure-engineer | 28 / 30 | unavailable: domain-1 4/6, domain-2 8/10 | - |
| ai-solutions-architect | 22 / 30 | unavailable: all four domains short by 2 | - |

The two unavailable courses need at least 4 and 8 more questions in those
domains. These are numbers of one SHA; availability is computed at run time and
open content PRs (#660) move them. Replenishment follows the existing evidence
process and is not part of A7.

## Policy differences from practice

| | practice (A4) | mock_exam |
| --- | --- | --- |
| items | filter, size | course quotas; `filter` and `size` refused |
| `expires_at` | last write + 30 days | start + `time_limit_minutes`, fixed |
| target of submit | current item | any item |
| actions | answer, skip | answer, clear, flag, unflag |
| grading | at answer, shown | at answer, stored, hidden until finalize |
| attempts | per answer | all at finalization |
| ends | no pending item, finish, replace, expiry | finish, replace (web), expiry; never automatically when all are answered |

Selection: uniform random without replacement inside each domain with a crypto
RNG, as `selectMockQuestions.ts` samples today; positions grouped by domain in
configuration order (web parity); option order random and stored.

## Data (one additive migration)

- `academy_session_item`: `domain_id` (needed to attribute a result after a
  question is withdrawn), `flagged boolean NOT NULL DEFAULT false`.
- `academy_session_action(session_id, action_key, action_hash, position,
  resulting_version)`, cascade. A4 keeps one key per item, which a revision
  would overwrite; receipts keep "same key, same payload, recorded result".
- A4 requires `selected_option_id` for a linked attempt. If A7-D2 records
  unanswered items, their attempts are inserted unlinked (A4's trigger and
  account cascade still cover them) and the constraint stays.

## Finalization

One function, inside the caller's transaction, after A4's lock order and the
session `FOR UPDATE`:

1. If already finished, return the stored result.
2. `instant = least(clock_timestamp(), expires_at)`; reason `expired` if the
   clock reached `expires_at`, else `ended_by_learner` or `replaced`.
3. Answered items: one attempt each with the stored correctness and domain,
   `attempted_at = instant`, so a practice answer given later stays latest.
4. Unanswered items still eligible: per A7-D2. Unanswered and changed or gone:
   withdrawn, no attempt, out of the denominator. No replacement question.
5. Store score, denominator, withdrawn count once; `version+1`; finished.

Changed content (A4 rule kept): an item answered while unchanged counts even if
it is later revised or quarantined; results then show only position, id, the
learner's choice, outcome and `contentChanged`. A submit on a changed item is
`question_unavailable`.

This amends one A4 sentence for mock: a late mutation returns
`session_finished` with the final snapshot and writes nothing **of the rejected
action**, but does commit the finalization. There is no grace period.

Who finalizes: web get, results, submit, finish, and start for that course. MCP
reads do not (A7-D3): A4 annotates them read-only under a read scope. They report
`expired:true, finalizationPending:true` with no score or feedback. Progress
reads never finalize, so an abandoned mock reaches progress only after a session
access; the web mock and dashboard screens make that read. A4's 90-day purge
must skip unfinalized mocks, or it would discard answers.

## Contract extensions (no new tool)

All additive to A4 schemas, before A4's deferred writes exist anywhere:

- start: `mode:"mock_exam"`; new error `mock_unavailable` with `deficits`.
- submit: `action` gains `clear`, `flag`, `unflag`; `optionId` only with
  `answer`; `skip` refused for mock.
- get: optional `position` (mock only) selects the returned item; without it the
  first unanswered, else the first. No server cursor.
- snapshot: adds `serverNow`; `items:[{position, answered, flagged,
  withdrawn}]`; `currentItem.selectedOptionId`. For an active mock `counts` has
  no `correct` or `skipped`: with free revision a correct count is a key oracle.
- results: active mock returns no outcome and no summary score; finished adds
  `summary.domains:[{domainId, title, correct, unanswered, total, withdrawn}]`.
- availability: one pure function; web
  `GET /api/practice-sessions/mock-availability`; for MCP an additive
  `mockAvailability` on `academy_course` behind the flag (A7-D6).

Annotations and scopes stay A4's. Finish stays destructive and idempotent in
effect: a second finish writes nothing.

## Cross-mode and abuse limits

A mock and a practice session of one course may be active together; practice or
the public bundle can reveal a key used in the mock. That is accepted: a mock is
self-study, not proctored. A4 daily caps count 30 items per mock (6 a day under
200 items; see A6-D3). Latency target and fixture are A4's; additionally measure
finalizing 30 items under the 2 s statement timeout.

## Web switch, rollout, rollback

Flag `ACADEMY_MOCK_SESSIONS`, exactly `on`, requires `ACADEMY_SESSIONS`. With it,
signed-in learners get a server mock that reuses the existing screens;
availability comes from the server; submission must not call `recordAttempt`
(use A6's `recordServerAttempt` after finalization, or sync). Guests keep the
client mock. An in-progress client mock at switch time finishes on the old path.

Rollback floor: A4 code that predates this policy must answer
`mode_not_available` for a mock row on get, submit, finish and results, never
apply practice projections (which disclose feedback). That is a required test in
A4 PR1 or A7 cannot be rolled back safely. Flag off hides mocks; rows stay.

## GO/NO-GO

- GO now: independent review.
- GO later, domain and web: owner GO on a fresh digest, A6 done (or the
  manifest changed, A7-D1), A4 PR1-2 merged with the refusal test.
- NO-GO MCP mock start, answer, finish: A4 D2.
- NO-GO MCP mock read: A4 D1 and D3.
- Content deficits block only the mock of those two courses.
- Stop: any pre-finalization correctness signal, a late answer applied, double
  attempts.

## Open owner decisions

1. A7-D1 Manifest order: A7 waits on A6 and so on A5, blocked by D2. Recommend
   a manifest PR letting A7 domain and web depend on A4 and the A6 web slice.
2. A7-D2 Unanswered items: record as incorrect (web parity), or leave
   unrecorded. Recommend record them whenever the mock has at least one answer,
   record nothing for a mock abandoned with none.
3. A7-D3 May an MCP read finalize an expired mock? Recommend no.
4. A7-D4 Answered items whose question is quarantined before finalization:
   count (A4 rule) or void. Recommend count and mark `contentChanged`.
5. A7-D5 Persist the cursor server side. Recommend no: navigation would bump the
   version and create false conflicts.
6. A7-D6 `mockAvailability` on public `academy_course`. Recommend yes; counts
   only.
7. A7-D7 Repeat variability: allow mocks with high overlap, with the bank size
   and "most questions repeat" disclosed, or require a ratio. Recommend allow
   and disclose; no new eligibility threshold.
