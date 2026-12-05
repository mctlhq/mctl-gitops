# Academy A7: mock exam policy on the unified session runtime

## Context

Issue mctlhq/mctl-academy#710 (epic #634, roadmap v1.2 / A7) asks to extend the
A4 state machine with a `mock_exam` policy: configured counts and per-domain
weights, unique eligible content, computed availability, server `expires_at`
with lazy atomic finalization, navigation and revision, withheld explanations,
atomic idempotent finish and rules for changed content, with no second tool
family. The manifest makes A7 depend on A6 (#709). The owner GO of 2026-12-05
allows research, a proposal that stays `proposed`, and independent review only.

It builds on `issue-707-academy-a4-session-runtime` ("A4") and
`issue-709-academy-a6-cross-host-resume` ("A6"). The domain and web parts do not
depend on A4 D2 or D3; MCP mock writes (D2) and MCP question text (D3) stay
closed. Under the manifest, A7 still waits for A6, which waits for A5.

Evidence is pinned to mctl-academy main
`5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`. Today the web mock is entirely
client side: `client/src/exam/session.ts` (client clock, free revision),
`persistence.ts` (`sessionStorage`), `selectMockQuestions.ts` (uniform per-domain
quota, typed shortfall), `components/MockFlow.vue:53-69` (attempts posted at
submit, unanswered ones too).

## User stories

- AS a learner I WANT a timed mock the server keeps, so a reload or another
  device shows the same questions, answers and remaining time.
- AS a learner I WANT no correctness or explanation before the mock ends.
- AS a learner of a course with too few questions I WANT to be told why mock is
  unavailable while practice keeps working.

## Acceptance criteria (EARS)

Retention
- IF a mock is still unfinished 90 days after `expires_at` THEN THE SYSTEM SHALL
  delete it without writing attempts, opportunistically at a start (A7-D8), and
  PRIVACY.md SHALL say so and that no deletion deadline is guaranteed.

Availability and selection
- THE SYSTEM SHALL offer a mock only if, in the eligible server bundle, every
  domain has at least its configured `mock_questions` unique questions and the
  quotas sum to `question_count`.
- IF not THEN start SHALL write nothing and return `mock_unavailable` with the
  per-domain need and eligible count; practice SHALL be unaffected.
- IF the bank cannot be read THEN THE SYSTEM SHALL return an error, not a
  deficit and not availability.
- THE SYSTEM SHALL select exactly the quota per domain without replacement, with
  no repeat inside a mock, no Mini Mock and no quota borrowing.

Time
- THE SYSTEM SHALL set `expires_at` from the database clock at start plus the
  course time limit and SHALL never extend it.
- WHEN a mutation reaches a session at or after `expires_at`, read from the
  database clock after the session lock, THE SYSTEM SHALL not apply it and SHALL
  finalize the session in the same transaction.
- WHEN a web session route, or a new start for the same course, touches an
  expired mock THE SYSTEM SHALL finalize it exactly once; no cron or worker.

Answers and disclosure
- WHILE a mock is active THE SYSTEM SHALL let the learner answer, change, clear
  and flag any item, version checked and idempotent.
- UNTIL the mock is finalized THE SYSTEM SHALL send no correctness, correct
  count, score, explanation, excerpt or other function of any key in any
  snapshot, replay, conflict, results response, progress read or log.
- WHEN a mock is finalized THE SYSTEM SHALL write its attempts, score and
  per-domain result atomically; a repeated finish SHALL change nothing.

Authority and compatibility
- THE SYSTEM SHALL add no tool, scope, service or model call, and SHALL register
  no MCP mutation while A4 D2 is (c).
- A pod that does not implement the mock policy SHALL refuse every route on a
  mock row and SHALL NOT purge an unfinished one (A4 "Required before PR1
  merges"); the A4 PR1 release is the rollback floor.
- Migrations SHALL be additive and reversible without deleting `attempts`.
- THE SYSTEM SHALL NOT present a mock as proctored, official or predictive
  (`LEGAL.md`, "What this project does not claim").

## Out of scope

MCP App and dashboard (A8); content authoring (existing evidence process);
Mini Mock; pass marks; guest server sessions; any activation.
