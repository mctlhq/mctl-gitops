# Design: issue-708-academy-a5-practice-mcp-app

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8` (A1 view merged as #730, A3
dashboard as #738). A4 means the `issue-707-academy-a4-session-runtime` proposal; its section
"Tracked by #746" holds the MCP tool, scope and confirmation design. Nothing here is built or
tested.

## What blocks the issue goal

| A5 needs | State on 2026-12-05 | Effect |
| --- | --- | --- |
| MCP start, submit, finish | #746; D2 decided: no scored MCP writes | no in-card answering |
| Question text in the host | D3 decided: written permission, or a separately approved licensed pilot set | no deployed card with bank questions |
| `academy:practice.read` / `.write` | read: decided, not created (#746); write: not created while D2 holds | no deployed grant |
| Session runtime | A4 PR1-PR2, not started | nothing to call yet |
| MCP read tools and mount | #746, not started | the view cannot be registered in the server |

#746 names A5 evidence from a local or synthetic App as a precondition for ever building the
writes. So A5 splits in two:

- **A5a, local evidence (decided, A5-D1 b):** the view plus a harness, under `tests/`.
- **A5b, external single-card acceptance (NO-GO):** needs a permitted question set (D3) and
  trusted learner confirmation (D2), or an explicit owner decision accepting web handoff as the
  product flow. Accepting web handoff does not replace D3 (bank questions still need it) or D2 (no
  scored MCP writes). Until then #708 stays open.

## Alternatives rejected

- Confirming on the web as if it met this issue: each score needs a trip out of the card, so the
  single-card flow and the 1 s target are not met. It is the path forward recorded for scoring
  (D2), and can close #708 only if the owner explicitly accepts web handoff as the product flow,
  which replaces neither D2 nor D3.
- Unscored in-card practice: needs feedback before a recorded first answer,
  which breaks first-answer scoring and A4's key rule.
- Answering through `ui/message` or a model tool call: a model turn per answer.
- A client-side engine over the public bundle inside the card: a second engine
  with no server progress.

## A5a: view and harness

One resource, `ui://academy/session/1.0.0`, MIME `text/html;profile=mcp-app`, hand-written single
file, bridge of `server/academy/catalog-widget.html` (parent-only messages, `ui/initialize`
`2026-01-26`, timeouts, `tools/call`, `textContent`). It reuses the A1 shell as a pattern
(`dashboard-widget.html` follows it too); it cannot be the A1 resource, which lives on anonymous
`/mcp`. A tool links one UI resource and `academy_get_session` serves both modes, so this is a
**session** view: 1.0.0 renders practice and, for `mock_exam`, only "continue on the web"; A8
publishes a new URI. `academy_get_progress` and the shipped A3 dashboard
(`ui://academy/dashboard/1.0.0`, `server/academy/dashboard-widget.mjs:19`) are untouched.

Code in A5a: the view and the harness live under `tests/`; there is no server resource, mount or
flag. Write tools are registered only by that harness, importing the A4 service and the #746
deferred schemas; production code gets no switch that registers them. A static test asserts that
`app.mjs` cannot reach the harness. A harness result is not evidence for #746. Server
registration (`server/academy/session/session-widget.{mjs,html}`, mounted only by the #746 read
mount when `ACADEMY_MCP_PRACTICE_APP=on`) is a later, gated step.

Fixtures are synthetic questions written for the harness, with random option
order and correct ids, so no published content or key is involved.

Stems and options use only backtick code spans
(`client/src/exam/markdown.ts`); the view implements that subset with text
nodes.

## Answerable flag

`_meta["ai.mctl.academy/answerable"]` is set by the server on get, start and submit results, true
only in a mount that registered the write tools (today only the harness). Absent, false or any other
value means a read-only card: question as text, no radios, no Start, Skip or End, "continue on the
web". A view cannot list tools and `serverTools` says nothing about which exist, so neither enables
controls. A host that strips result `_meta` gets the read-only card.

## Card state machine

```
delivered result -> stale view --Continue--> get -> question
question --select--> selected --Check answer--> pending
pending --ok--> feedback --Next (no call, held snapshot)--> question | summary
pending --typed conflict--> notice + server snapshot -> question
pending --timeout/unreadable/busy--> unknown --Retry (same key)--> pending
unknown --Reload--> get (key dropped; nothing resent)
any --401/403--> cleared      any --not_found--> "session no longer exists"
```

- No session in the delivered result: "Start practice" only with `serverTools`
  and `answerable` true (harness only today).
- Idempotency key: one UUID per confirmed choice, from
  `crypto.getRandomValues`, memory only. It dies with the iframe; after a
  remount the card reads, it never replays.
- Skip is its own button; End session needs an inline second activation
  (`confirm()` is not available in a scripts-only sandbox).
- `blocked:"all_remaining_withdrawn"`: explain, offer End session.
- Withdrawn or changed items show the A4 projection ("this question changed").
- Summary: `academy_session_results` (#746 design), 10 items a page, one call
  per click.
- `viewReceipt`: passed back if the result carried it; the card works without.
  It is not authorization (A4, "Tracked by #746", "Learner authority").

## Host constraints carried from A1

- No host-supplied card namespace in MCP Apps 2026-01-26: no persistence, no
  restored in-card position; the server snapshot is the only memory.
- Hosts proxy `tools/call`. Read-only in-card calls were observed working in claude.ai and
  ChatGPT web on 2026-12-05 for the catalogue and dashboard views
  (`docs/mcp-public-launch.md`, `docs/mcp-personal-dashboard.md`); other hosts are `NOT_RUN`.
  Non-read in-card calls are `NOT_RUN` everywhere. A host that asks the user to approve each
  non-read call would break the flow; that is a matrix row, not an assumption.
- Spec obliges hosts to hide app-only tools from the model. A host without Apps
  support ignores that metadata and lists submit to the model. The server cannot
  tell the callers apart. This is why activation hangs on D2.
- Hosts may cache tool metadata and UI by URI: after the dashboard flag was turned on, ChatGPT web
  still drew the old view, likely because it held tool metadata from before the flag
  (`docs/mcp-personal-dashboard.md`; not verified). The view is immutable per URI.
- The model sees the stem in the originating result and may hint. Practice makes
  no integrity claim; keys are public in the repository anyway.

## Load budget

A 10-question session: 1 get or start, 10 submits, 0 calls for Next, 1 results
page: about 12 calls, tripled if a legacy host opens a session per call. Token
limit 60/min is comfortable. The 600/min `/mcp/me` limit is shared by everyone
behind one vendor egress address: at 3 answers a minute per learner it saturates
near 200 concurrent learners, or near 65 in the tripled case. The MCP-channel
caps of 20 sessions and 200 items a day (A4 D7) also apply. No limit changes. A 429 is shown as
"service busy", never retried automatically.

## Latency

- Server: A4 T14 fixture (200,000 synthetic attempts, 15 concurrent learners),
  extended in the harness to MCP submit; bearer check and consent lock are included only once #746
  provides them, and the report says which were measured. Measured
  request to response, network excluded; report p50/p95/max and statements.
- Host: from the activation event to the frame after feedback is in the DOM,
  `performance.now()` inside the view, read by the local harness only (the view
  sends no telemetry). In a commercial host it can only be observed by screen
  recording during a separately approved pilot, and needs at least 100 samples
  before a p95 is stated. Local numbers are not host numbers.

## Fallback

| Host | Behaviour |
| --- | --- |
| Apps with `serverTools`, `answerable` true | full card (harness today) |
| Apps with `serverTools`, not answerable | question read-only, no radios or Start |
| Apps without `serverTools` | question shown read-only, "continue on the web" |
| No Apps | text and `structuredContent` as the session tools return them |

The web link `/practice?course=<id>` (the shipped dashboard links it too) resumes the same session
only once A6 (#709) has moved the web practice screen to sessions; before that the card must not say
it does. A link appears only with `openLinks` and the fixed Academy origin.

## Size and verification

Budget: raw at most 40,960 B, gzip -9 at most 12,288 B (A3 numbers; A1 is
15.8 KB raw). Verification: simulated host unit tests, then the official
`AppBridge` in headless Chromium in both protocol eras as A1 did; keyboard and
320 px checks there. Commercial hosts stay `NOT_RUN`.

## Rollout, rollback, GO/NO-GO

A5a rolls nothing out. If the view is ever registered: #746 flags first, then
`ACADEMY_MCP_PRACTICE_APP`; rollback turns it off, hosts holding the URI fall back to text; no
migration.

- GO now: independent review of this amended proposal.
- GO later for A5a: review resolved, owner GO on a fresh digest, and `a3` and `a4` done as the
  manifest orders them: #706 is closed; #707 (domain and web adapter) is open.
- NO-GO server registration of the view: until #746 delivers an MCP read mount.
- NO-GO A5b (external single-card acceptance): until D3 permits a question set and trusted learner
  confirmation exists, or the owner accepts web handoff as the product flow. The handoff does not
  replace D3 or D2: a card showing bank questions needs D3 either way.
- NO-GO any deployed card with Academy bank questions: without D3 written permission. The licensed
  pilot exception needs its own approval and does not lift D2.
- Stop: a pre-answer key leak, a submit without a learner activation in tests,
  or a write tool reachable from production code.

## Owner decisions

Decided 2026-12-05 by the repository owner, recorded on mctl-academy#707
(https://github.com/mctlhq/mctl-academy/issues/707#issuecomment-7434844193). Every row below was
accepted as recommended, except D2 and D3 of A4, which Codex reviewed at the
owner's request (D3 with a change). None of this approves implementation.

| Id | Decision (decided) |
| --- | --- |
| A5-D1 | (b): build A5a local evidence only; #708 stays open |
| A5-D2 | Stay with no MCP writes until A5a and A2 evidence exists, then decide once; this blocks A5 external acceptance (A2, #705, is closed; A5a evidence does not exist yet) |
| A5-D3 | Remount: one explicit "Continue" click, no automatic read on mount |
| A5-D4 | Two steps: select, then "Check answer" |
| A5-D5 | Real host pilot: ChatGPT and Claude with the owner's own account, separately approved, only after the A5b gates |
| A5-D6 | (b): split slices into manifest work items with slice-level dependencies. Implemented in part, see below |

How A5-D6 stands: mctlhq/.github#459 split the web and host milestones (`a4`/`a4-mcp`,
`a6`/`a6-hosts`) and made `a7` depend on the web `a6`. It added **no** separate A5a or A8a work
item: `a5` is one item (external acceptance) on `a3` and `a4`, and `a8` depends on the whole of
`a5`, `a7` and `a4-mcp`. The manifest is authoritative for dependencies; where it is coarser than
the A5-D6 text, the manifest applies.

## Still open

1. Slice items for A5a and A8a. Recommend no further manifest change now: A8-D1 (a) already holds
   A8a back. Revisit when A5a has produced useful host evidence.
2. Accepting web handoff as the product flow for #708 (the manifest's alternative to D2 evidence in
   the card). It would replace neither D3 nor D2. Recommend not yet; decide after A5a evidence, and
   then amend #708's criterion explicitly.
3. The licensed pilot set under D3 (A4 "Still open", item 1). Recommend defining nothing before #746
   is selected. With D2 unchanged such a pilot could show questions but not score answers in the
   card.
4. Approval of the actual host pilot (A5-D5 fixes its shape, not its start). Recommend asking only
   after the A5b gates.
