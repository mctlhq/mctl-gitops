# Academy A9: evidence-backed learning companion

## Context

Issue mctlhq/mctl-academy#712 (epic #634, roadmap v1.2 / A9) asks to design
minimal optional tools for gap analysis, a learning plan, explanations and
sources, from authorized real progress, the existing evidence policy and
eligible content. The manifest makes A9 optional and dependent on A8 (#711), A3
(#706) and A6 (#709, now the web resume milestone). The owner GO of 2026-12-05
(tail goal, block 4) allows research, a `proposed` proposal and independent
review only.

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
- THE first domain of the plan SHALL equal the existing `recommendDomain`
  result for the same input.
- THE SYSTEM SHALL list a course domain with no eligible question as having no
  published questions, never as solved or as a gap of zero.
- IF progress cannot be read THEN THE SYSTEM SHALL show an error and no plan,
  zero or "all solved".
- THE plan SHALL state that it covers server-recorded attempts only and SHALL
  claim no readiness, pass likelihood or official status.

Tools and data
- IN the first slice THE SYSTEM SHALL add no MCP tool, scope, input argument,
  table or migration, and SHALL leave `content` and `structuredContent` of every
  existing tool unchanged.
- THE SYSTEM SHALL send a host no data class beyond what the current consent
  text covers (counts overall and per domain, and values derived only from them
  and public course data).
- UNTIL written permission (or an approved licensed pilot set) exists THE SYSTEM
  SHALL send no question, option, explanation, excerpt, per-question outcome,
  question id or per-question source to any AI host.
- WHERE a learner wants an explanation or sources THE SYSTEM SHALL offer a link
  to the signed-in web page.
- IF a later slice discloses anything finer than the current consent text THEN
  it SHALL require new disclosure text, an explicit new consent and PRIVACY.md
  parity before the first such response.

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
- Server p95 of `academy_get_progress` with the plan stays within the A4 target
  of 200 ms, measured on synthetic data; the added payload is at most 2 KiB for
  a seven-domain course.
- The changed view stays within its size budget, with empty CSP allowlists.

## Out of scope

Chat tutor, free-text questions to a model, generated or translated questions,
automatic answering, goals or exam-date storage, notifications, new scopes,
MCP writes, publishing content or skills, any production or account action.
