# Academy A5: interactive practice MCP App, single-card flow

## Context

Issue mctlhq/mctl-academy#708 (epic #634, A5) asks for practice in one active
MCP Apps card: questions, feedback and completion through direct app tool calls,
with no mandatory model call or new chat turn per answer.

The epic manifest as changed by mctlhq/.github#459 (owner approved 2026-12-05)
defines `a5` as the practice card with **external single-card acceptance**,
depending on `a3` (#706, closed 2026-12-05) and `a4` (#707, now the shared
session domain and web adapter). That acceptance is unchanged and stays open
until a permitted question set (D3) and trusted learner confirmation (D2) exist,
or the owner explicitly accepts web handoff as the product flow. Accepting web
handoff replaces neither D3 nor D2: showing bank questions still needs D3, and
no scored write over MCP follows from it. **A synthetic, local prototype is
evidence under #708 only and does not close it.**

This proposal builds on `issue-707-academy-a4-session-runtime` ("A4") and does
not restate it. The MCP session tools it needs are issue #746 (work item
`a4-mcp`), no longer part of A4. A4 D2 (decided): no scored writes over MCP; the
path forward, when wanted, is that the learner submits the choice on a
signed-in, same-origin Academy page. A4 D3 (decided): no Academy question-bank
payload (questions, options, explanations, excerpts) to AI hosts without written
permission; a separately approved pilot may use a small, explicitly licensed set
passing the same eligibility and evidence checks, with fresh consent for any
further learner data. So the #708 goal cannot be delivered in a deployed system
today; the owner decision A5-D1 (b) is to build local evidence only (A5a). The
proposal stays `proposed`.

Evidence is pinned to mctl-academy main
`56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. The A1 view (#730) shipped in 0.1.126
(`server/academy/catalog-widget.html`) and the A3 dashboard (#706) in 0.1.127
(`server/academy/dashboard-widget.html`); both are on in labs.

## User stories

- AS a connected learner I WANT to practise in one card, answer by an explicit
  choice and see feedback in place SO THAT I need no model turn per answer.
- AS a learner I WANT a remounted or stale card to show where my session really
  is, and never to submit something I did not choose.
- AS a learner in a host without MCP Apps I WANT an honest text answer and a way
  to continue on the web.
- AS the owner I WANT this to produce the evidence needed to revisit D2 without
  exposing any scored write in production.

## Acceptance criteria (EARS)

Tools and view
- THE CARD SHALL show answer controls or "Start practice" only if the result
  `_meta["ai.mctl.academy/answerable"]` is exactly `true`; the server default is
  absent, and only a mount that registers the write tools may set it. The flag
  is a display capability, not authorization.
- THE SYSTEM SHALL use only the session tools designed for #746
  (`academy_get_session`, `academy_session_results`, and the deferred start,
  submit and finish, schemas in A4 `design.md`, "Tracked by #746"); it SHALL add
  no other practice tool.
- THE SYSTEM SHALL provide one self-contained versioned session view with empty
  CSP allowlists, no external reference and no `innerHTML`. It SHALL stay under
  `tests/` until #746 delivers an MCP read mount; any later server registration
  SHALL be behind a default-off flag with both MCP endpoints unchanged while off.
- THE CARD SHALL submit only after the learner selected an option and activated
  a separate confirm control (A5-D4); it SHALL make one call per activation, at
  most one in flight, and SHALL NOT retry by itself.
- THE CARD SHALL NOT call `ui/message`, `ui/update-model-context` or storage.

Spoilers and authority
- UNTIL the server has committed the answer THE CARD SHALL receive and show no
  correct option, explanation, excerpt or any function of the key (A4 rule).
- THE SYSTEM SHALL treat `visibility:["app"]` and annotations as UI hints only;
  no requirement may rely on them as authorization.
- WHILE A4 D2 holds THE SYSTEM SHALL register no MCP start, submit or finish
  tool outside a local test harness.
- THE HARNESS SHALL use only synthetic questions, never the Academy bank.

Recovery
- IF a submit is rejected, times out or returns an unreadable result THEN THE
  CARD SHALL NOT show it as recorded; a manual retry SHALL reuse the same
  idempotency key and payload.
- IF the server returns a conflict with a snapshot THEN THE CARD SHALL replace
  its state, drop the pending selection and key, say that the session moved and
  wait for a new choice.
- WHEN the card is remounted THE CARD SHALL treat the delivered result as
  possibly old: no answer control is enabled until the learner activates
  "Continue" and a current snapshot has been read.
- IF a call is refused for authorization THEN THE CARD SHALL remove all session
  content and say the app may need to be reconnected.

Fallback and accessibility
- IF the host does not declare `serverTools` THEN THE CARD SHALL show no answer
  control; the text result SHALL stay readable.
- THE CARD SHALL be operable by keyboard alone and at 320 CSS px width, with
  labelled radio options, 44 px targets, focus moved to the new heading after a
  learner action and status changes announced politely.

Acceptance and evidence
- A synthetic or local result SHALL be recorded as evidence under #708 and SHALL
  NOT close it; the external single-card acceptance stays open until a permitted
  question set and trusted learner confirmation exist, or the owner explicitly
  accepts web handoff as the product flow. Such an acceptance SHALL NOT replace
  D3 or D2.

Measurement
- THE SYSTEM SHALL report two separate figures: server p95 of MCP submit
  (target <= 200 ms) and click-to-painted-feedback p95 in a host (target <= 1 s).
  Neither SHALL be claimed from the other, and an unrun host is `NOT_RUN`.

## Out of scope

New domain rules, tools or scopes; the MCP session tools and scopes themselves
(#746); web resume (A6, #709) and the host round trip (#747); mock mode (A7, A8);
production flags, client registration, real accounts, paid inference.
