# Design: issue-746-academy-a4-mcp-host-surface

Proposal for issue #746 (work item `a4-mcp`), mctl-academy at `9a1b135` (0.1.146); later main is 0.1.147 with `server/` unchanged. It extends the section "Tracked by #746" of the A4 proposal and the A5 proposal. Status `proposed`; GO_RESEARCH only: nothing here approves implementation, a scope, a flag, a client registration or a deployment. The owner's decisions D2-P and D3-P (2026-12-09) are recorded on mctlhq/mctl-academy#746. The working copy with history is mctlhq/mctl-academy#838.

## Design

References are in [evidence.md](evidence.md).

### Shape

```
host (ChatGPT or Claude) -- /mcp/me -- bearer check -- eligibility(user, client id, deadline)
   not eligible: today's server, unchanged
   eligible:     today's tools + session adapter + view 1.0.0
session adapter -- channel "mcp" -- A4 service -- PostgreSQL -- same rows the web reads
```

No new engine, service, database or migration. Two eligible-or-not server builders are chosen per
request; the modern (2026-07-28) handler is created once for each, since its factory receives no
identity (`server/academy/mcp-protocol.mjs`, `createModernMcp`).

### Adapter

New `server/academy/session/mcp-tools.mjs`, taken from `tests/session-app/session-harness.mjs`.
The harness is **not** production-ready and must not be copied as is:

| Harness behaviour | Production requirement |
| --- | --- |
| `get`, `results`, `finish` call the service with no channel, so it defaults to `web` | pass `mcp` on all five; with web mocks on, the default would let MCP finalize a mock |
| only `userId` is checked | check token scope and consent scope per tool |
| accepts `mode: "mock_exam"` | `mode` is `practice` only |
| `viewReceipt` optional and ignored by the server | required on submit, verified |
| the full payload is repeated in `content` text | short summary without bank text |
| synthetic bank | production bank behind the content gate |
| limits set to infinity | existing limits plus a per-learner bucket |
| stub bearer | the existing verifier |

The view moves byte for byte to `server/academy/session/session-widget.{html,mjs}` (the place the
A5 proposal names). URI and SHA-256 pin stay; the harness reads the same file. Any byte change is a
new URI. Its raw size is 40,817 of a 40,960 B budget, so a 1.1.0 would need an owner budget
decision; the pilot does not need one.

### Tools

Input schemas are those of the harness (`SESSION_SCHEMAS`), all strict, with `mode` narrowed to
`practice`. No schema has a user field.

| Tool | Visibility | readOnly | destructive | idempotent | openWorld | Scopes | View link |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `academy_get_session` | model, app | true | false | true | false | practice.read | 1.0.0 |
| `academy_session_results` | app | true | false | true | false | practice.read | none |
| `academy_start_session` | app | false | false | true | false | read + write | none |
| `academy_submit_answer` | app | false | false | true | false | read + write | none |
| `academy_finish_session` | app | false | true | true | false | read + write | none |

`results` becomes app-only (the harness leaves it model-visible): the model has no need for keys and
explanations. Only `get` is model-visible, so "start practice" in chat is one model call to `get`;
the card then offers Start, or Continue, and every later step is a direct app call.

#### Wire contract the unchanged view needs

- Empty card with Start: an error result `not_found` with
  `_meta["ai.mctl.academy/course"].id` and `_meta["ai.mctl.academy/answerable"] = true`.
- Read-only card: no `answerable`. It has **no in-card refresh** (Continue needs `answerable`, the
  same bit that enables answering). In the read-only phase a refresh is a new model call to `get`.
- No permitted content: a typed error `content_not_permitted` with no snapshot. An active snapshot
  cannot simply drop the stem and options; the view treats that as unreadable.
- Write upgrade: when writes are enabled and the pilot learner holds only `practice.read`, the
  model-visible `get` asks for the union of read and write before it returns an answerable card.
  Test: read-only consent, upgrade, decline, then Start.
- Results: only the summary and, per item, position, status, correctness, `contentChanged` and the
  stem, which is all the view draws. The service projection also carries options, keys, explanations
  and sources; the adapter removes them from results.

Each tool also declares `securitySchemes` (`oauth2` with its scopes), which ChatGPT uses to offer
re-authorization.

### Scopes and consent

Reuse the A4 design "Scopes, step-up, CIMD and rollback" as written: scopes
`academy:practice.read` and `academy:practice.write`, latch `ACADEMY_PRACTICE_SCOPES`, baseline-only
metadata, union challenge so a step-up never narrows consent, effective scopes = token scopes
intersected with consent, rollback floor, operator revoke command.

Amendments to it (owner decision O4):

1. `practice.write` is created, and CIMD rows may request both (A4 D5 allowed read only).
2. A practice scope is refused unless the signed-in user and the exact client id are the pilot pair,
   at authorize, at consent continuation, at code issue and at refresh. Client rows cannot be
   limited per user, so these checks are the gate. The provider accepts the practice scopes while
   public metadata and default scopes stay at the baseline.
3. ChatGPT is reported to open its linking UI from a tool result carrying
   `_meta["mcp/www_authenticate"]` rather than from HTTP 403. The adapter returns that form from
   `get` for an eligible learner who lacks a scope. Neither host's behaviour is verified.
4. Fallback if a host cannot step up: for the pilot pair only, the authorize hook adds practice
   scopes to the request **before the provider signs the consent query** (the consent page returns
   that query byte for byte, so it cannot be changed later). It adds read only; it adds write only
   once D2 is amended and writes are enabled. Nothing is granted without the consent screen.

The consent page disables Allow for an unknown scope today, so its labels and the Connected apps
dialog change in the same pull request, together with `PRIVACY.md`, which now says a connected app
cannot read answers or questions.

### Write path

The service gains an optional hook run inside the write transaction after the user row lock. It
(a) takes `academy_oauth_lock_consent(user, client, scopes)` in the lock order of the A4 design and
(b) **re-reads the very token row** that passed the bearer check (revocation, expiry, audience,
client status, scopes) on the same connection. The lock alone checks only the pair's current
consent: after disconnect and reconnect an old bearer would pass it. Test with a request paused
between bearer check and transaction.

`start` also runs a purge in a second transaction after its own, even when the first refused
(`service.mjs:258-316`). The MCP adapter turns that purge off; web starts keep purging.

The same change passes `client_id` into `answerItem`; the column exists and is never written today,
although `PRIVACY.md` says the app is recorded.

### View receipt

`_meta["ai.mctl.academy/viewReceipt"]` on `get`, `start` and `submit` results: HMAC (key derived
from the server secret) over user, client, session, version, position, question revision and a 15
minute expiry, at most 256 characters. `viewReceipt` stays optional in the schema and is enforced by
the handler, so a missing one reaches the recovery path. View 1.0.0 returns it on submit and takes a
fresh one from the submit result.

Order on submit: live authorization, content gate, then **exact replay** (same idempotency key and
payload hash returns the recorded result even with an expired receipt, as the service already
replays before checking the version, `policy.mjs:970-976`), then the receipt, then the write.

A missing, invalid or expired receipt on a new write answers `isError: true`,
`structuredContent.error.code = "stale_item"` with a valid `snapshot`, and `answerable` plus a fresh
receipt in `_meta`, which the unchanged view adopts.

What it does: stops a model that sees tool results but not `_meta` from submitting, if app-only
visibility ever failed. What it does not do: prove a gesture, or stop a host or script holding the
token. View 1.0.0 sends no receipt on start or finish; those write no attempt.

### Content gate

A reviewed file `content/mcp-pilot-allowlist.yaml` (under CODEOWNERS, so the owner's approval is in
git): course id and, per question, its id and a **disclosure digest** over every field a host may
receive: stem, options, correct option, explanations, source titles and links. `questionRevision`
is not enough: it covers neither the key nor explanations nor sources
(`question-bank.mjs:17-24`). The server computes the digest from the loaded bank and refuses a
mismatch, so any such edit needs a new owner approval.

1. **Gate inside the transaction.** Before any MCP write and before any MCP read, conflict or replay
   projection, every stored item of the session is checked. A refusal is
   `content_not_permitted` and changes no attempt, item or version. Filtering only the response
   would be too late: submit records the attempt before it projects.
2. **Selection.** For the pilot account and course, `start` on both web and MCP draws from the list.
   The same filtered candidates must feed both the history lookup (`service.mjs:412`) and the pure
   planner, which reads the bank again (`policy.mjs:1622-1629`). Resumed and replayed sessions do
   not select, so check 1 covers them. With the pilot off, web behaviour is unchanged.

A session opened before the pilot may hold unlisted items; end it on the web first. Source
`excerpt` fields are removed (the view treats them as optional); titles and links stay.

The stem and options of the current question are in `structuredContent`, which ChatGPT documents as
visible to the model. Moving them to `_meta` would hide them from the model, not from the host, and
needs view 1.1.0. Not in the pilot.

### Web resume

`/practice` uses server sessions only with `ACADEMY_WEB_PRACTICE_SESSIONS=on`, which is global and
off. Without it the website cannot resume a session made in the card. Recommended: a per-account
switch, so that `/api/sign-in-options` reports `webPracticeSessions` only for the signed-in pilot
account, and the other learners see no change. The alternative is the global flag with its own A6
decision (open items are listed in `docs/web-practice-sessions-matrix.md`).

### Eligibility, deadlines, limits, telemetry

- `ACADEMY_MCP_PRACTICE_PILOT_LOGIN` and `ACADEMY_MCP_PRACTICE_PILOT_CLIENT`. The login is the
  GitHub login of the pilot account, the same pattern as `MCTL_ACADEMY_STATS_ADMINS`; the server
  resolves it to a `user.id` and compares ids from then on. The client is a keyword, `chatgpt` or
  `claude`, which code maps to the exact CIMD client id (`https://chatgpt.com/oauth/client.json`,
  see `docs/mcp-cimd.md`), one at a time. So no id has to be handed over, and no value containing
  `:` goes into a plain env var. If the login does not resolve to the owner's account, fall back to
  a user id given as a secret value.
- `ACADEMY_MCP_PRACTICE_DISCLOSE_UNTIL` and `_WRITE_UNTIL`: dates (`YYYY-MM-DD`, end of day UTC)
  from the D3 and D2 approvals. The server checks them on every call; missing, unreadable or past
  means off, also for an existing token and a cached tool list. A forgotten flag cannot extend a
  permission.
- Limits: existing 600/min per address and 60/min per token, plus 60/min per learner on session
  tools. The `mcp` daily caps (20 sessions, 200 items) are charged when a session is **created**
  over MCP; answers given over MCP in a web-created session do not count against them. Accepted for
  one account.
- Audit: `answered_via` and `client_id` on the item.
- Timing: one new line for pilot traffic only, with server-chosen tool label, outcome and duration.
  The existing `ACADEMY_MCP_REQUEST_LOG` is service-wide and copies some caller-chosen strings; the
  pilot does not rely on it.

### Failure behaviour

| Case | Result |
| --- | --- |
| expired or revoked token | 401; the card clears |
| missing scope | refusal with challenge; no write |
| stale version, other tab answered | typed conflict with snapshot; nothing resent |
| lost response | Retry with the same key; one attempt |
| content list or revision mismatch | no bank text |
| write flag off | write tools absent; card read-only |
| host without MCP Apps | short text and `structuredContent`; practise on the web |

## Current-state evidence

Code: mctl-academy `9a1b135dcdfd` (0.1.146), `origin/main` on 2026-12-08. Deployment: mctl-gitops
`platform-gitops/services/labs/mctl-academy/values.yaml` read at `3d4bc3e`. "Code" means read, not
run: no test suite was run for this proposal.

Update 2026-12-09: `origin/main` is 0.1.147 (`9259ca5`). `server/`, view 1.0.0 and the harness are unchanged since `9a1b135`; view 2.0.0 changed under the revised A8-D5 budget (63,214 B raw). Nothing in this proposal depends on 2.0.0.

### Production

| Fact | Evidence |
| --- | --- |
| Image 0.1.146 | values.yaml |
| `ACADEMY_MCP`, `_AUTH`, `_CIMD`, `_APPS`, `_DASHBOARD`, `_MOCK_AVAILABILITY`, `_STUDY_PLAN`, `ACADEMY_STUDY_PLAN_WEB`, `ACADEMY_SESSIONS` on | values.yaml; `ACADEMY_SESSIONS` since gitops `fa1d3d701`, 2026-12-08 |
| `ACADEMY_WEB_PRACTICE_SESSIONS`, `ACADEMY_MOCK_SESSIONS` not set | values.yaml |
| Session routes mounted | anonymous `POST /api/practice-sessions/start` answers 401, 2026-12-08 |
| Scopes advertised: `academy:progress.read offline_access` | both well-known documents and the 401 challenge, 2026-12-08 |

### Code

| Fact | Where |
| --- | --- |
| Only two scopes; one required | `server/academy/mcp-auth.mjs:49-51` |
| Verifier checks token, expiry, revocation, audience, client, consent for the one required scope | `server/academy/bearer.mjs:56-75`, `:101-104` |
| Consent page knows only two scopes | `client/src/services/oauthConsent.ts:10-11` |
| `/mcp/me` limits 600 per address, 60 per token, no per-learner bucket | `server/academy/mcp-me.mjs:134-145`, `mcp-auth.mjs:57-62` |
| No session tool or session view registered | `server/academy/mcp-me.mjs:276-294` |
| `registerTools` gets no identity | `server/academy/mcp-me.mjs:124-132` |
| Personal MCP mounted before the session runtime is built | `server/app.mjs:157`, `:212` |
| Service defaults channel to `web` | `server/academy/session/service.mjs:290`, `:495`, `:548`, `:653`, `:711` |
| The shared service refuses `mcp` only for mocks; for practice, D2 is held solely by not registering tools | `service.mjs:123-131`, `:334-337` |
| Daily caps web 40/1000, mcp 20/200 | `server/academy/session/policy.mjs:68-72` |
| Question selection: history lookup, then the planner reads the bank again | `service.mjs:412-427`, `policy.mjs:1622-1629` |
| `questionRevision` covers neither key, explanations nor sources | `session/question-bank.mjs:17-24` |
| Purge runs in a second transaction after every start | `service.mjs:258-316` |
| `client_id` column never written | `migrations/1755900000000_practice-sessions.mjs:111`, `session/store.mjs:717-726` |
| Deleting attempts deletes that learner's sessions | same migration, trigger at `:143-150` |
| Web practice switch is global | `server/app.mjs:234-239` |
| Auth pool 4, app pool 6 | `server/db-pool.mjs:16` |

### Harness and view

| Fact | Where |
| --- | --- |
| Five tools, strict schemas | `tests/session-app/session-harness.mjs:39-93` |
| `get`, `results`, `finish` without channel | `session-harness.mjs:191`, `:202`, `:230` |
| Only `get` links the view; only `submit` is app-only | `session-harness.mjs:189`, `:218` |
| Stub bearer, no scopes | `session-harness.mjs:244-259` |
| View sends the receipt on submit only | `tests/session-app/session-widget.html:634` |
| View needs explanations and `sources[].title`; excerpt optional | `session-widget.html`, `readFeedback` |
| View 1.0.0 40,817 of 40,960 B | `tests/session-app/CONFORMANCE.md:6-8` |
| AppBridge 18/18 (practice), 30/30 (mock): local, not CI | `CONFORMANCE.md:20`, `:115` |
| Submit p95 30.68 ms: stub bearer, no consent lock, no receipt, no network | `CONFORMANCE.md:34-76` |
| Every commercial host row `NOT_RUN` | `CONFORMANCE.md:23-32` |

### Decisions already recorded

| Decision | Where |
| --- | --- |
| D2, D3 (with the licensed pilot exception) | #707, 2026-12-05 |
| A4 D1, D4, D5, D7, D10, D11 on scopes, caps, disconnect, rollback floor | A4 proposal, "Owner decisions" |
| A5-D1 to D6; D5: host pilot on the owner's account, ChatGPT and Claude, separately approved | A5 proposal |
| A8-D5 budget of view 2.0.0 raised to 65,536 / 16,384 B, not yet applied | #711, 2026-12-08 |
| No #746 proposal exists in mctl-gitops | directory listing at `3d4bc3e` |

### Content

`content/LICENSE`: all rights reserved; redistribution needs prior written permission. `LEGAL.md`
says it is operating policy, not reviewed by a lawyer.

### Not checked

Content digests of the A4 and A5 proposals were not recomputed (the command was refused in this
environment). Retention terms of ChatGPT and Claude were not reviewed.

## Decisions

Status 2026-12-09: the coordinator relays that the owner accepted D2-P, D3-P and O3 to O5 as recommended. That is not yet recorded in writing on #746; see [implementation-plan.md](implementation-plan.md), "Decisions as relayed". The text below is the draft the acceptance refers to.

### D2: scored writes over MCP

#### What the hosts give (documentation read 2026-12-09)

| Question | ChatGPT | Claude | MCP Apps 2026-01-26 |
| --- | --- | --- | --- |
| App-only tools hidden from the model | `_meta.ui.visibility` supported; effect not described in detail | not documented in the pages read | host MUST hide them |
| Confirmation of an in-card write | annotations influence confirmation; behaviour for widget calls not documented | approval prompts with "Allow always"; widget calls not documented | host MAY ask |
| Server-verifiable human action | none documented (its client certificate identifies ChatGPT, not a click) | none documented | none |
| Calls without approval | not documented | Research mode may call connector tools without further approval | not covered |

Sources: developers.openai.com/plugins/reference, /plugins/build/mcp-server, /plugins/build/auth;
support.claude.com article 11175166; claude.com/docs/connectors/building;
github.com/modelcontextprotocol/ext-apps, specification 2026-01-26. A missing statement is not
proof of absent behaviour.

Conclusion: **trusted learner interaction cannot be verified.** The #634 gate (server-verifiable
confirmation bound to user, session, question, option and version) is not met by any design here.

#### Options

| | A: keep D2 | B: pilot exception (recommended if in-card answering is the goal) | C: web confirmation |
| --- | --- | --- | --- |
| In-card answering | no | yes | choose in card, confirm on web |
| Single-card goal | not met | met | not met |
| New risk | none | a model, host or token holder could record a scored answer | little |
| Cost | PRs 1 to 5 | plus PR 6 | new unscored-proposal storage and page, not designed |

#### Draft amendment D2-P (option B)

> As an exception to D2, and as a waiver of the #634 confirmation gate for this pilot only, Academy
> may accept start, submit and finish of **practice** sessions over MCP for one named account (the
> owner's) and one named host at a time, until `<date, at most 30 days after activation>`. Conditions:
> separate write scope granted on a consent screen; app-only visibility; server checks of scope,
> consent and eligibility on every call; view receipt on submit; consent lock in the write
> transaction; `answered_via` and client id recorded; write flag that removes the tools. The owner
> accepts that these do not prove a human chose the answer, and that such answers count in the
> owner's progress and cannot be removed selectively. D2 stays in force for every other account,
> host and mode.

The exception ends by switching the flag off. Extending it needs a new decision.

### D3: question text to AI hosts

| Option | For | Against |
| --- | --- | --- |
| a. Synthetic questions | no rights question | needs a second bank; the website cannot resume it; progress is meaningless. Fit for local tests only |
| b. Listed original Academy questions (recommended) | smallest disclosure; full round trip | selection restricted for the pilot account; list upkeep when a question changes |
| c. Whole course | no selection restriction | about 90 questions disclosed |
| d. Third-party content with verified redistribution rights | none needed here | no such set identified |

Every option other than a needs written permission. A sandboxed iframe does not keep text from the
host: the server's result passes through the host, which can read and retain it, and erasure in
Academy does not reach that copy.

#### Draft permission D3-P (option b)

> I, as the rights holder of the Academy content, permit sending to `<ChatGPT, later Claude>`, for
> one account (mine), until `<date>`, the questions listed in `content/mcp-pilot-allowlist.yaml`
> (`<N>` questions of agentic-ai-builder): stem and options of the current question, and after my
> answer the correct option, explanations, source titles and links, and in the results page the stems
> of the session's questions. No source excerpts. A change to any of these fields ends the permission
> for that question. I accept that
> the host, including its model, may see and retain this text. They pass the same eligibility and
> evidence checks as the website. D3 stays in force for everything else.

Suggested N: 30 (three default sessions). The A4 text also asks for fresh consent for any further
learner data: the practice consent screen provides it.

### Owner decision matrix for GO_IMPLEMENTATION

| Id | Decision | Recommendation | If refused |
| --- | --- | --- | --- |
| O1 | D2: A, B or C | B, as D2-P, at most 30 days | read-only card; #746 write criteria stay open |
| O2 | D3: set, size, hosts, term (becomes the server deadline) | option b, 30 questions, D3-P, 30 days | no bank text; only synthetic local tests |
| O3 | Web resume: per-account switch or global flag | per-account | no web continuation in the pilot |
| O4 | Create `academy:practice.read` (and `.write` only with O1 = B); amend A4 D5; allow the fallback that adds practice scopes to the consent request for the pilot pair | yes | no personal session tools |
| O5 | Governance: publish this as the #746 proposal in mctl-gitops; add `a4-mcp` to the dependencies of `a5` in the manifest | yes | graph keeps allowing `a5` before `a4-mcp` |

Needed later, not now: `PRIVACY.md` wording; approval of the content list; each flag activation;
the real host pilot (A5-D5); whether a successful read-and-write pilot changes any criterion.

## Authorization and compatibility

### Per operation

All rows also require: valid unexpired token for `/mcp/me`, client not disabled, eligible account
and exact client id, the disclosure deadline not passed (and the write deadline for writes),
sessions runtime on.

| Operation | Token and consent scopes | Flag | Extra |
| --- | --- | --- | --- |
| `academy_get_session` | progress.read, practice.read | `ACADEMY_MCP_SESSION_READ` | content gate |
| `academy_session_results` | progress.read, practice.read | same | content gate, trimmed items |
| `academy_start_session` | plus practice.write | `ACADEMY_MCP_SESSION_WRITE` | consent lock and token re-check, `mcp` daily cap on creation |
| `academy_submit_answer` | plus practice.write | same | consent lock and token re-check, content gate, view receipt, version, revision, key |
| `academy_finish_session` | plus practice.write | same | consent lock and token re-check, content gate, version |
| view `ui://academy/session/1.0.0` | progress.read | `ACADEMY_MCP_PRACTICE_APP` | static document, no data |
| web `/api/practice-sessions` | cookie and same origin | `ACADEMY_SESSIONS` | unchanged |

`ACADEMY_MCP_SESSION_READ` requires `ACADEMY_PRACTICE_SCOPES`, `ACADEMY_SESSIONS` and
`ACADEMY_MCP_AUTH`. `_WRITE` requires `_READ`. A flag whose requirement is missing is ignored with
a boot warning.

### Consent lifecycle

| Event | Effect |
| --- | --- |
| connect | baseline only |
| first practice call by the pilot pair | re-authorization naming consented scopes plus practice.read (plus write only when writes are enabled) |
| decline | progress tools keep working; no practice |
| authorize with fewer scopes and `prompt=consent` | the whole client pair is revoked (existing trigger); said on the consent page |
| disconnect | next request refused; sessions kept |
| account deletion | everything cascades |
| latch rollback | first revoke every grant carrying a practice scope |

### Existing clients

| Client | Effect |
| --- | --- |
| anonymous `/mcp` | none |
| `/mcp/me`, not eligible (including #824 review accounts) | none: byte-identical |
| operator-registered clients | none: scopes frozen unless updated one by one |
| pilot account, any other client id | none |

### Hosts

| Capability | ChatGPT web | Claude web | Other hosts |
| --- | --- | --- | --- |
| CIMD sign-in to `/mcp/me` | origin trusted | origin trusted (A3 observed) | out of pilot |
| Read-only in-card call | observed 2026-12-05, other views | observed 2026-12-05, other views | `NOT_RUN` |
| Write in-card call | `NOT_RUN` | `NOT_RUN` | `NOT_RUN` |
| Scope step-up | `NOT_RUN`; third parties report it needs `securitySchemes` and `mcp/www_authenticate` | `NOT_RUN`; not documented | `NOT_RUN` |
| App-only hidden from model | `NOT_RUN` | `NOT_RUN` | `NOT_RUN` |
| `_meta` hidden from model | documented, `NOT_RUN` | `NOT_RUN` | `NOT_RUN` |
| `structuredContent` seen by model | documented as yes | not documented | n/a |
| Desktop and mobile apps | `NOT_RUN` | `NOT_RUN` | `NOT_RUN` |

Use a developer-mode (unpublished) app in ChatGPT for the pilot, separate from any V1 submission.
Refresh the app after each flag change: hosts cache tool metadata.

## Threat model

Extends the A4 threat rows. Residual risks are not removed by the design.

| Threat | Control | Residual |
| --- | --- | --- |
| Model submits an answer by itself | app-only visibility; write scope; receipt only in `_meta` | **host that ignores visibility and exposes `_meta`; cannot be detected by the server** |
| Script or host with a stolen token answers | 900 s access token, rotation, disconnect, per-token and per-learner limits | **possible until revoked** |
| Auto-approval ("Allow always", Research mode) | none server-side; operator instruction not to use them in the pilot | **yes** |
| Prompt injection from question or other tool text | text nodes only in the view; no tool takes free text | model may still be influenced in chat |
| Another learner's session (IDOR) | learner id from the token row; `user_id` predicate on every query | none known |
| Non-pilot account reaches the tools | eligibility at listing and at call, and at scope grant | configuration error; byte-identity test |
| Scope creep or lockout | baseline metadata, authorize hook, union challenge, rollback floor | every CIMD row may name the scope; forced narrow consent signs out that client |
| Write after disconnect, or old token after reconnect | consent lock and re-check of the same token row inside the write transaction | none known after PR 1 and 6 |
| Permission outlives its term | server-checked deadlines | wrong date configured |
| Content edited after approval | disclosure digest over all disclosed fields | none known |
| Replay, double click, retry | idempotency key and payload hash; version | none known |
| Stale card or second tab | version and revision check, snapshot, no replay | none known |
| Mock reached through session tools | channel `mcp`, `mode` practice only, test | none known |
| Key before answer | A4 projection; key recovery tests (T19) | keys are public in the repository: spoiler protection only |
| Bank redistribution | D3 gate in the transaction, fail closed, trimmed results, no excerpts, no text in `content` | **host retention, outside our erasure** |
| Pilot attempts pollute progress | own account; origin recorded | **no selective delete: deleting attempts also deletes the learner's sessions; origin is lost once a session is purged (90 days)** |
| Logs leak learner data | fixed key set, no arguments | none known |
| Flood through the shared vendor address | existing 600/min | shared with other users of the same host; the pilot adds little |
| #824 reviewers see write tools | listing only for the pilot pair; metadata unchanged | scanning with the pilot account would show them: use another account |

### Erasure and revocation

Disconnect revokes the grant and keeps sessions (A4 D10). Account deletion cascades attempts,
sessions, quotas and connections. Clear history deletes attempts and sessions. None reaches text
already delivered to a host; the consent copy and `PRIVACY.md` must say so.

### Stop conditions

Switch writes off at once on an answer the owner did not choose or an app-only tool visible to the
model. Switch reads **and** writes off on bank text outside the list or any cross-account result.

## Activation and rollback

Each step is its own owner approval and its own gitops change. Smoke test and `/mcp`, `/mcp/me`
checks after each, as in `docs/mcp-release-runbook.md`.

#### Read phase (needs O2, O4; not D2)

| Step | Change | Check | Rollback |
| --- | --- | --- | --- |
| 0 | release with PRs 1 to 5, all new flags off | `/mcp` and `/mcp/me` transcripts unchanged | previous image |
| 1 | pilot user and client (secrets), disclosure deadline | nothing visible yet | remove |
| 2 | `ACADEMY_PRACTICE_SCOPES=on` | metadata and 401 challenge unchanged; non-pilot refused a practice scope | see "scope floor" |
| 3 | web practice switch for the pilot account | other accounts unchanged | switch off |
| 4 | content list (PR 7) merged and released, only after the written D3 approval naming it | list loads | empty list |
| 5 | `ACADEMY_MCP_SESSION_READ`, `ACADEMY_MCP_PRACTICE_APP` | phase R | flags off |

#### Write phase (optional; needs the written D2 amendment)

| Step | Change | Check | Rollback |
| --- | --- | --- | --- |
| 6 | release with PR 6, write flag off | read phase unchanged | previous image |
| 7 | write deadline, `ACADEMY_MCP_SESSION_WRITE` | phase W | flag off |

#### End of window

Write flag, read flag and view flag off, content list emptied, app disconnected, results recorded.
The server deadlines apply even if this is missed.

### Emergency disable, fastest first

A wrong or unwanted write: steps 1 and 2. Bank text where it should not be: steps 1, 2 **and 3**.

1. The owner disconnects the app (Connected apps): next request refused.
2. `ACADEMY_MCP_SESSION_WRITE` off: write tools gone, website unaffected.
3. `ACADEMY_MCP_SESSION_READ` off: no session payload over MCP.
4. `ACADEMY_MCP_CIMD` off: cuts every CIMD client, progress reading included. Last resort.

Flag changes go through gitops and a pod restart, so step 1 is the immediate one.

### Scope floor

Turning session flags off keeps the latch on. Going below the release of PR 2, or turning
`ACADEMY_PRACTICE_SCOPES` off, first needs every grant with a practice scope revoked (operator
command from PR 2). Otherwise those refresh tokens fail `invalid_scope` and progress reading is
lost until reconnect.

### What cannot be rolled back

Attempts recorded over MCP stay (clear history removes all attempts, not only these). Text
delivered to a host stays with the host. There is no migration to reverse.

## Dependencies

The EpicDefinition (`mctlhq/.github`, `roadmap/epics/academy-mcp-first.yaml`) stays authoritative.
This is a proposal to it, not a change.

```
a4 #707 (closed)  --> a4-mcp #746 --> a5 #708 --> a6-hosts #747
a3 #706 (closed)  ------------------> a5            ^
a4 --> a6 #709 (open; web code merged, flag off) ---+
a7 #710 (closed) + a5 + a4-mcp --> a8 #711 (later; not touched)
#824 V1 Personal: no edge to any of the above
```

| Edge | Today in the manifest | Proposal |
| --- | --- | --- |
| `a5` after `a4-mcp` | missing (`a5` depends on `a3`, `a4`) | add: external acceptance cannot happen without the tools |
| `a6-hosts` after `a6`, `a4-mcp`, `a5` | present | keep |
| pilot web resume after `a6` | `a6-hosts` only | keep; the per-account switch is an `a6` slice |

### Which pull request serves which issue

| Issue | Pull requests | Closes it? |
| --- | --- | --- |
| #746 | 1, 2, 3, 6, 7 | only if O1 = B and the criteria are met; the pilot exception is narrower than the issue, so the owner decides |
| #708 | 3 (registration), phase W evidence | external single-card acceptance, after the pilot |
| #747 | 4, acceptance steps 5 to 8 | after the host round trip |
| #709 | 4 | no: the global web switch is its own decision |
| #711 | none | untouched |
| #824 | none | independent; keeps its read-only surface |
