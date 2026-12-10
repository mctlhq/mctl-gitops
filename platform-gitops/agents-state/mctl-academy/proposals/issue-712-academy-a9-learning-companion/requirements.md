# Academy A9: evidence-backed learning companion

## Context

Issue mctlhq/mctl-academy#712 (epic #634, roadmap v1.2 / A9) asks to design
minimal optional tools for gap analysis, a learning plan, explanations and
sources, from authorized real progress, the existing evidence policy and
eligible content. A9 is optional. The owner GO of 2026-12-05 (tail goal, block
4) allows research, a `proposed` proposal and independent review only.

Owner decisions of 2026-12-05, recorded on #712: A9-D1..D7 (listed in
`design.md`) and the manifest decision X1. Under X1 the manifest item bound to
#712 is the counts-only slice A9a and depends on A3 (#706) only; the rest of
#712 moves to the unbound item `a9-explanations`, behind A9a, A8 (#711) and A6
(#709). The manifest change is mctlhq/.github#461; until it is merged, the
earlier manifest (A9 behind A8, A3 and A6) is authoritative. None of this
approves implementation, a deployment or a flag.

Two recorded owner decisions (2026-12-05, #707) shape the scope: no scored
writes over MCP (A4 D2) and no Academy question-bank payload (questions,
options, explanations, excerpts) to AI hosts without written permission (A4
D3), except a separately approved, explicitly licensed pilot set that passes the
same eligibility and evidence checks, with fresh consent for further learner
data. "A4" and "A8" below are those proposals.

Evidence is pinned to mctl-academy main
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8` (version 0.1.128).

## Evidence matrix

| Fact | Evidence |
| --- | --- |
| One personal tool, read-only, counts overall and per domain for one course; identity only from the token row; a failed read is a typed error | `server/academy/progress-tool.mjs:94-141` |
| Counts and the "recommended next" rule are shared by web and MCP | `shared/progress.mjs:69-139,151-162` |
| The web Progress page computes from the device log (`getStoredAttempts()` is the default), which holds guest, unsent and server-refused rows | `client/src/dashboard/DashboardScreen.vue:28-35`; `client/src/services/progressStore.ts:55-63,646-648`; `docs/mcp-personal-dashboard.md` ("Parity with the web") |
| The dashboard view already receives the recommended domain in view-only `_meta` and links to web mistakes and domain practice | `server/academy/progress-tool.mjs:134-139`; `docs/mcp-personal-dashboard.md` ("The view") |
| The consent text promises counts only, overall and per domain, and no answers or questions | `client/src/content/consentCopy.ts`; `PRIVACY.md:61-63` |
| One resource scope, `academy:progress.read`, plus `offline_access` | `server/academy/mcp-auth.mjs:38-40` |
| Eligible bundle items carry stem, options, flags, explanations, objective and source title, URL and excerpt | `scripts/build-content-bundle.mjs:79-99` |
| Public MCP carries no question, answer, explanation or source | `server/academy/catalog.mjs:17-19`; `client/src/seo/mcpGuide.mjs:86` |
| Content is all rights reserved; redistribution needs written permission | `content/LICENSE` |
| The server has no inference SDK among its dependencies | `package.json` `dependencies` |

## User stories

- AS a signed-in learner I WANT to see where my gaps are and what to practise
  next, from my recorded progress.
- AS a learner using an AI host I WANT that plan without handing the host more
  about me than I agreed to.
- AS a learner who wants to understand a mistake I WANT to reach the
  explanation and its sources.
- AS the maintainer I WANT no model cost, no invented questions and no change to
  what counts as evidence.

## Acceptance criteria (EARS)

Gap analysis and plan
- THE SYSTEM SHALL compute the plan with a pure, deterministic function over the
  eligible bundle, the learner's server-recorded latest attempts and the mock
  domain weights; no model call, no randomness, no stored plan.
- ON the web THE plan SHALL be computed only for a signed-in learner, only from
  the response of a successful server read of their attempts
  (`GET /api/attempts`), never from the device log.
- IF the learner is a guest, or the read fails, or its body is malformed THEN
  THE SYSTEM SHALL show no plan; a guest keeps the existing device-local
  Progress numbers, which are not called a plan.
- IF any attempt row of that response is not an object with a string question
  id, a boolean correctness and a finite attempt time THEN the body SHALL count
  as malformed.
- IF the progress owner changes, the learner signs out or a clear starts while
  the read is in flight THEN its response SHALL be discarded, and a plan already
  shown SHALL be removed.
- AFTER a clear THE next read SHALL start only once the `DELETE` has completed.
- IF the `DELETE` failed THEN, within the same page session (until a reload) and
  until a clear succeeds, the plan SHALL say that clearing did not reach the
  server. No failed-clear marker is stored, so nothing is required after a
  reload.
- WHILE the web plan flag is off THE `sign-in-options` body SHALL be unchanged,
  the client SHALL make no plan read, and the flow SHALL cause no new
  `api_response` log line.
- WHEN the device log holds guest, unsent or server-refused rows THE plan SHALL
  not change because of them.
- WHEN `recommendDomain` returns a domain THE first step of the plan SHALL be
  that domain; WHEN it returns `null` THE plan SHALL contain no step in state
  `work`.
- THE SYSTEM SHALL list a course domain with no eligible question as having no
  published questions, never as solved or as a gap of zero.
- IF progress cannot be read THEN THE SYSTEM SHALL show an error and no plan,
  zero or "all solved".
- THE plan SHALL state that it covers attempts saved to the account only, that
  it can differ from this device's numbers, and SHALL claim no readiness, pass
  likelihood or official status.

Tools and data
- IN the first slice THE SYSTEM SHALL add no MCP tool, scope, input argument,
  table or migration, and SHALL leave `content` and `structuredContent` of every
  existing tool unchanged.
- THE SYSTEM SHALL send a host no data class beyond what the current consent
  text covers (counts overall and per domain, and values derived only from them
  and public course data).
- THE SYSTEM SHALL send an AI host no question-bank payload (question, option,
  explanation, excerpt, or a source tied to a question) for any item that is not
  covered by written permission or by the separately approved, licensed pilot
  set. Permission for some items SHALL open nothing for the others.
- BEFORE any per-question outcome, question id or other learner data beyond the
  current consent text reaches a host, even for a permitted item, THE SYSTEM
  SHALL require new disclosure text, a fresh explicit consent and PRIVACY.md
  parity.
- IF a request would return payload for an uncovered item THEN THE SYSTEM SHALL
  omit it; a test with a permitted and an unpermitted item SHALL prove that.
- WHERE a learner wants an explanation or sources THE web Progress page, and a
  card in a host that declares `openLinks`, SHALL offer a link to the signed-in
  web page. Text-only hosts get no new link in this slice, because `content` is
  unchanged.

Decided limits (A9-D2, D5, D6, D7)
- IN AI hosts THE plan SHALL have domain granularity only. Per-objective detail
  is permitted on the web by A9-D2; no task of this proposal builds it.
- THE SYSTEM SHALL ask for and store no learner input such as an exam date or a
  time budget.
- THE web plan list SHALL be behind `ACADEMY_STUDY_PLAN_WEB`, default off.
- THE SYSTEM SHALL publish no skill over MCP under this proposal.

Authority and cost
- THE SYSTEM SHALL provide no tool or view action that answers, grades, edits or
  clears progress, and no question generation.
- THE SYSTEM SHALL require no inference for practice, mock, gap analysis or plan.
- ANY inference paid for by Academy SHALL require a separate proposal and
  separate owner approval; none is requested here.
- THE SYSTEM SHALL add no tool unless the proposal for it records why
  `academy_catalog`, `academy_course`, `academy_get_progress` and the A4 read
  tools cannot serve the need.

## Non-functional

- No new service, database, dependency, worker or limit change.
- No accepted proposal sets a latency target for the progress read (the A4
  200 ms figure is for a web answer submit). This proposal sets one: server p95
  of `academy_get_progress` with the plan flag on is at most 200 ms and at most
  10 ms above the flag-off p95. Method, fixed before measuring: the in-process
  personal MCP app against a local Postgres, with rate limits raised only
  through the harness's injected `limits` (no production limit changes);
  synthetic data of 100 learners, each with three attempts on every published
  question of every course, then `ANALYZE`; one measured learner and course
  (the course with most published questions); concurrency 1; per run 200
  discarded warm-up calls and 2000 measured calls; five runs per flag state,
  alternating off and on; p95 by nearest rank per run; the compared value is the
  median of the five. IF the five flag-off p95 values differ among themselves by
  more than 10 ms THEN the result is inconclusive and counts as not met.
- The added `_meta` payload is at most 2 KiB for every course (four domains each
  at the pinned SHA) and for a synthetic eight-domain course.
- A privacy review of the plan payload and the web read is recorded before any
  flag is turned on.
- The changed view stays within its size budget, with empty CSP allowlists.

## Out of scope

Chat tutor, free-text questions to a model, generated or translated questions,
automatic answering, goals or exam-date storage, notifications, new scopes,
MCP writes, publishing content or skills, any production or account action.
