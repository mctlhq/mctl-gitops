# Design: issue-708-academy-a5-practice-mcp-app

Pinned: mctl-academy `5e4d7af2024d97c91d97ed1c3d5eb1e60928aa3d`; A1 view PR #730
head `b8fd235366f24d165547e42bb89255b630bf5236`. A4 means the
`issue-707-academy-a4-session-runtime` proposal. Nothing here is built or tested.

## What blocks the issue goal

| A5 needs | A4 state | Effect |
| --- | --- | --- |
| MCP start, submit, finish | specified, deferred; D2 recommends (c), no scored MCP writes | no in-card answering |
| Question text in the host | D3 recommends no; MCP read off until written permission | no deployed card with questions |
| `academy:practice.read` / `.write` | proposed, created by nobody; D1, D4, D5, D11 | no deployed grant |
| The runtime and read tools | A4 PR1-PR4, themselves gated | nothing to call yet |

A4 names "A5 evidence from a local or synthetic App" as a precondition for ever
building the writes. So A5 splits in two:

- **A5a, local evidence (buildable after its gates):** the view plus a harness.
- **A5b, activation (NO-GO):** needs the owner to change D2, grant D3 and an A4
  amendment. If D2 stays (c), A5's acceptance is not met and #708 stays open.

## Alternatives rejected

- D2 (b), confirm on the web: each score needs a trip out of the card, so the
  single-card flow and the 1 s target cannot be met. It remains an A4 option.
- Unscored in-card practice: needs feedback before a recorded first answer,
  which breaks first-answer scoring and A4's key rule.
- Answering through `ui/message` or a model tool call: a model turn per answer.
- A client-side engine over the public bundle inside the card: a second engine
  with no server progress.

## A5a: view and harness

One resource, `ui://academy/session/1.0.0`, MIME `text/html;profile=mcp-app`,
hand-written single file, bridge of `catalog-widget.html` in #730 (parent-only
messages, `ui/initialize` `2026-01-26`, timeouts, `tools/call`, `textContent`).
It reuses the A1 shell as a pattern; it cannot be the A1 resource, which lives
on anonymous `/mcp`. A tool links one UI resource and `academy_get_session`
serves both modes, so this is a **session** view: 1.0.0 renders practice and,
for `mock_exam`, only "continue on the web"; A8 publishes a new URI.
`academy_get_progress` and the A3 dashboard are untouched.

Code: `server/academy/session/session-widget.{mjs,html}`, registered only by the
A4 MCP read mount when `ACADEMY_MCP_PRACTICE_APP=on`. If A4 PR4 is not built
(D3 refused), the view stays under `tests/` with the harness and there is no
server resource or flag. Write tools are registered
only by a harness module under `tests/`, importing the A4 service and the A4
deferred schemas; production code gets no switch that registers them. A static
test asserts that `app.mjs` cannot reach the harness.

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
- Summary: A4 `academy_session_results`, 10 items a page, one call per click.
- `viewReceipt`: passed back if the result carried it; the card works without.
  It is not authorization (A4, "Learner authority").

## Host constraints carried from A1

- No host-supplied card namespace in MCP Apps 2026-01-26: no persistence, no
  restored in-card position; the server snapshot is the only memory.
- Hosts proxy `tools/call`; in-card calls are NOT_RUN in every commercial host.
  A host that asks the user to approve each non-read call would break the flow;
  that is a matrix row, not an assumption.
- Spec obliges hosts to hide app-only tools from the model. A host without Apps
  support ignores that metadata and lists submit to the model. The server cannot
  tell the callers apart. This is why activation hangs on D2.
- Hosts may cache tool metadata and UI by URI: the view is immutable per URI.
- The model sees the stem in the originating result and may hint. Practice makes
  no integrity claim; keys are public in the repository anyway.

## Load budget

A 10-question session: 1 get or start, 10 submits, 0 calls for Next, 1 results
page: about 12 calls, tripled if a legacy host opens a session per call. Token
limit 60/min is comfortable. The 600/min `/mcp/me` limit is shared by everyone
behind one vendor egress address: at 3 answers a minute per learner it saturates
near 200 concurrent learners, or near 65 in the tripled case. A4 caps of 20
sessions and 200 items a day also apply. No limit changes. A 429 is shown as
"service busy", never retried automatically.

## Latency

- Server: A4 T14 fixture (200,000 synthetic attempts, 15 concurrent learners),
  extended to MCP submit including bearer check and the consent lock; measured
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
| No Apps | text and `structuredContent` as A4 returns them |

The web link `/practice?course=<id>` resumes the same session only once A6 has
moved the web practice screen to sessions; before that the card must not say it
does. A link appears only with `openLinks` and the fixed Academy origin.

## Size and verification

Budget: raw at most 40,960 B, gzip -9 at most 12,288 B (A3 numbers; A1 is
15.8 KB raw). Verification: simulated host unit tests, then the official
`AppBridge` in headless Chromium in both protocol eras as A1 did; keyboard and
320 px checks there. Commercial hosts stay `NOT_RUN`.

## Rollout, rollback, GO/NO-GO

Nothing to roll out for A5a beyond a flag that stays off. If ever activated:
A4 flags first, then `ACADEMY_MCP_PRACTICE_APP`; rollback turns it off, hosts
holding the URI fall back to text; no migration.

- GO now: independent review of this proposal.
- GO later for A5a: owner GO on a fresh digest, A5-D1 (b), A5-D6 (b) with its
  manifest PR merged (else A3 and A4 done as issues), A3 merged and A4 PR1 merged (which carries A2 and A4's
  PR1 decisions). Registering the view in the server additionally needs A4 PR4
  and therefore PR3-4's D1-D5 and D11.
- NO-GO A5b (deployed in-card answering): until the owner changes D2, grants D3,
  creates `practice.write` and amends A4.
- NO-GO any deployed question card: until D3, whatever D2 says.
- Stop: a pre-answer key leak, a submit without a learner activation in tests,
  or a write tool reachable from production code.

## Open owner decisions

1. A5-D1 How to proceed while A4 D2 is (c). (a) wait, (b) build A5a local
   evidence only, (c) re-scope #708 to a read-only card. Recommend (b); #708
   stays open. (c) is of little use before A6 and needs D3 anyway.
2. A5-D2 Revisit A4 D2 after A5a and A2 evidence: web confirm (D2 b), a view
   receipt on allowlisted hosts with an explicit waiver of the #634 gate
   (D2 a), or stay (c). Recommend stay (c) until that evidence exists, then
   decide once; this blocks A5 acceptance.
3. A5-D3 Remount: one explicit "Continue" click, or an automatic read on mount.
   Recommend the click: chat history can remount many cards on shared limits.
4. A5-D4 Select then "Check answer", or one tap. Recommend two steps.
5. A5-D5 Real host pilot (hosts, account, samples, recording). Recommend ChatGPT
   and Claude with the owner's own account, separately approved, only after A5b
   gates.
6. A5-D6 Slice-level dependencies, one decision for A5-A8. The manifest links
   whole issues, and A4, A5a and the A6 web slice can each be only partly
   complete. (a) strict: nothing starts until every upstream issue is done;
   (b) a `mctlhq/.github` manifest PR splits slices into work items with these
   dependencies: A5a on A3 and A4 PR1; A6 web slice on A4 PR1-2; A7 domain and
   web on A4 PR1-2 and the A6 web slice; A8a on A5a and A7 PR1-2. Recommend (b).
   Until it is decided and merged, (a) applies: no A5-A8 task starts on a
   partially complete dependency. This replaces separate A6 and A7 ordering
   decisions.
