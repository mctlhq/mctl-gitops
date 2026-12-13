# Design: issue-746-academy-a4-mcp-practice-pilot

Pinned: mctl-academy `9259ca5ab807b4d59e382ec834a1da2a9b59b27a` (release 0.1.147).

## Pilot exception D2-P (text for the GO)

> As an exception to A4 D2, and as a waiver of the #634 confirmation gate for this pilot only,
> Academy may accept start, submit and finish of **practice** sessions over MCP, never mock, for
> the owner's account and one client id of one host at a time, ChatGPT first and then Claude,
> from 00:00 UTC on the write date W until the end of the pilot window (D+30 00:00 UTC,
> exclusive, where D is the activation date). Conditions: the separate scope
> `academy:practice.write` granted on a consent screen; app-only visibility of the three write
> tools; server checks of scope, consent and eligibility on every call; the view receipt on
> submit; `academy_oauth_lock_consent` and a token re-check inside the write transaction;
> `answered_via = 'mcp'` and the client id recorded; the flag `ACADEMY_MCP_SESSION_WRITE`, which
> removes the tools. The owner accepts that none of these proves a human chose the answer, that
> such answers count in the owner's progress, and that they cannot be removed selectively. The
> exception ends at the window end or when the flag is off; extending it needs a new decision.

## Permission D3-P (text for the GO)

> As the rights holder of the Academy content, the owner permits Academy to send to ChatGPT, and
> after it to Claude, for the owner's account only, within one window from D 00:00 UTC to D+30
> 00:00 UTC (exclusive) covering both hosts in sequence, the questions of `agentic-ai-builder`
> listed in `content/mcp-pilot-allowlist.yaml` (at most 30): the stem and options of the current
> question; after the answer, the correct option, the explanations and the source titles and
> links; on the results page, the stems. Never source excerpts. A change to any of these fields of
> a listed question ends the permission for that question. The listed questions pass the same
> eligibility and evidence checks as the website. The owner accepts that the host and its model
> provider may see and keep this text. A4 D3 stays in force for everything else.

D, W and the Claude switch date C are not part of the digest-bound text. Each is stated in an
owner comment on #746 before it is set ("Activation record").

## Amendments to A4 (superseding text; issue-707 files are not edited)

1. **A4 D5**, issue-707 `design.md:1192` ("CIMD rows all or none ..."). New: "CIMD rows: `clientRegistrationAllowedScopes` = `academy:practice.read` and
   `academy:practice.write`, after the floor. The server grants a practice scope only to the
   pilot pair of #746, checked at authorize, consent continuation, code issue and refresh. For the
   pilot pair only, the consent-request fallback of #746 may add the practice scopes to the
   consent request. Operator rows get no practice scope; their `scopes` and `specDigest` stay
   unchanged."
2. **A4 D1**, `design.md:1188`, and the scope table rows at `design.md:344-345`. New: "Create `academy:practice.read`
   and `academy:practice.write` behind `ACADEMY_PRACTICE_SCOPES`; the write scope is granted only
   under D2-P."
3. **A4 authorize hook**, `design.md:1083-1088` ("while the MCP tools flag is off, refuses only
   widening"). New: "For practice scopes the hook refuses any pair that is not the pilot pair, and
   refuses a scope whose phase is not effective, also when an existing consent covers it; a
   refresh carrying such a scope fails with `invalid_scope` and changes no consent row."
4. **A4 threat row**, `design.md:1121`, residual "CIMD rows all allowed". New residual: "CIMD rows
   of all eight trusted origins (`mcp-auth.mjs:32-41`; A4 assumed two) may name the practice
   scopes; the pilot-pair check is the only fence."
5. **A4 MCP writes deferred**, `design.md:1168-1171`: its preconditions are met for this pilot
   only (O1, A5a local evidence, D2-P as the #634 waiver, O4).

A4 D4 (practice scopes advertised only in the per-tool 403) is unchanged: the fallback
advertises nothing.

## Tools

Input schemas are A4's (issue-707 `design.md:1007-1028`), strict, `mode` narrowed to
`practice`, no user field.

| Tool | Visibility | Read-only / destructive | Scopes beyond `progress.read` | Phase |
| --- | --- | --- | --- | --- |
| `academy_get_session` | model, app | yes / no | `practice.read` | read |
| `academy_session_results` | app | yes / no | `practice.read` | read |
| `academy_start_session` | app | no / no | `practice.read`, `practice.write` | write |
| `academy_submit_answer` | app | no / no | `practice.read`, `practice.write` | write |
| `academy_finish_session` | app | no / yes | `practice.read`, `practice.write` | write |

Three builders (today's; read; read and write) are prebuilt at boot and picked per request after
the bearer check. `mountPersonalMcp` runs
before the session service exists (`server/app.mjs:157` versus `:215`), so it moves after it.

View 1.0.0 moves byte for byte from `tests/session-app/session-widget.html` into
`server/academy/session/` with its pin. It sends `viewReceipt` on submit only (`:634`) and shows
the two new error codes as a generic refusal (accepted). It enables answering only on
`_meta["ai.mctl.academy/answerable"] = true`; the server sets it on get, start and submit results
only when the write phase is effective and the effective scopes include `practice.write`, and
omits it otherwise. Get (also a `not_found` get), start and submit results carry
`_meta["ai.mctl.academy/course"] = { id, title }` of the pilot course, course metadata and not
bank text: the view starts the first session from it (`:331`). The current projection carries
source excerpts (`policy.mjs:1291`), so an MCP projection drops them and withholds the key and
explanations before the answer. `content` is one fixed template per tool, filled only with
numbers, the session status and an error code (PR3 defines them, T13 pins them).

**Amendment of 2026-12-12 (no open session; view 1.1.0).** ChatGPT renders no view for a tool
result with `isError` (observed on chatgpt.com on 2026-12-12: a progress error and the session
`not_found` came back as bare JSON, while a progress result rendered its view). The first session
starts from the card, and the start tool is app only, so a `not_found` get left the learner with
no way to start. Superseding text: a get by course that finds no open practice session of that
course answers a result, not an error, with `structuredContent` `{ snapshot: null }`, the fixed
get template, the course key and, when the write phase is effective for the caller, the
answerable flag (no receipt: there is no item). A get by session id that finds nothing, and every
other refusal, stays a typed error. The served view becomes `ui://academy/session/1.1.0`: 1.0.0
plus one reading, a null snapshot is "no practice session is open", delivered or read by course.
1.0.0 stays pinned under `tests/`; the 1.1.0 bytes are pinned in the repository like 1.0.0 was.
Hosts cache a view by URI, so a connection made before the change needs its tools refreshed once.
Other in-card refusals are still error results and stay invisible in ChatGPT; that is a known
gap, not covered by this amendment.

**Amendment of 2026-12-12 (view 1.4.0: results Back, source links).** The answer feedback named
its sources by title only, with no address and nothing to click, so a learner could not read
them; and the results list of a finished session had no way back to its summary. Superseding text
for the link rule of issue-708 (`design.md:149`, "a link appears only with `openLinks` and the
fixed Academy origin"), for the practice view only: besides the Academy link, each feedback
source whose address parses with the `https:` scheme is a link that the view asks the host to
open (`ui/open-link`), only when the host declares `openLinks`; without it, or when the host
refuses, the address is shown as text. No other scheme is used, and the view still holds no
literal URL but the Academy origin (T10). The addresses come only from the question bank's
sources, which the content lint holds to the SOURCES.md allowlist. The projection sends each
title and link pair once (several excerpts of one page were one entry repeated). Back hides the
results list and returns to the summary without a tool call. The served view becomes
`ui://academy/session/1.4.0`; 1.3.0 stays pinned. Implementation: mctlhq/mctl-academy#905 and
mctlhq/mctl-academy#906.

**Amendment of 2026-12-13 (typed refusals as results; view 1.6.0).** The amendment of 2026-12-12
(no open session) left every other in-card refusal an error result, invisible in ChatGPT: the
host hands the view no `structuredContent` for a result with `isError`, so the card reads a
refused write as an unknown outcome ("could not confirm", observed on chatgpt.com on 2026-12-12,
recorded on mctlhq/mctl-academy#747) and a refused read as unreadable. View 1.5.0 works around
the write case by reading the session again; it cannot name the refusal, and a refused read has
no workaround. Superseding text for "every other refusal stays a typed error": a session tool
whose request passed authorization and was then refused by the service or the content gate
answers a result without `isError`, with the same `structuredContent` the error carried
(`{ error: { code } }`, plus `snapshot` where the code carries one) and the same `_meta` (course
key, answerable flag, receipt) under the same rules. Its `content` stays the fixed refusal line
naming the code (R11), so a model that reads the result still reads a refusal. No session tool declares an
`outputSchema` (an SDK validates a result without `isError` against it); one added later must
admit this refusal shape, with and without `snapshot`. This covers the
service codes (`not_found` by session id, `mode_not_available`, `version_conflict`,
`stale_item`, `question_unavailable`, `session_finished`, `item_already_answered`,
`daily_limit_reached`, `session_busy`, `temporarily_unavailable`), `content_not_permitted`, and
the phase and runtime refusals `not_available` and `unavailable`. Unchanged and still error
results: the authorization refusals (`unauthorized`, `insufficient_scope`, `invalid_token`), so a
host still sees a failed call it may answer by reconnecting; the per-learner limit (fixed `429`
line); an unmapped failure (fixed line, unknown outcome, R11); schema errors and unknown tools
(R9, R10). Nothing about what is written changes: a refusal still writes nothing, and the timing
line still logs the refusal code as its outcome, never `ok`. The served view becomes
`ui://academy/session/1.6.0`: 1.5.0 plus one reading, a result without `isError` whose
`structuredContent` carries `error.code` is the typed refusal it already handles; it keeps
reading the error shape too, and looks for `error.code` before it reads a success. 1.5.0 stays
pinned. A host that cached 1.5.0 keeps it until its tools are refreshed once (ChatGPT: "Refresh
tools"), the step every earlier view change needed. Until then 1.5.0 reads the new shape no worse
than ChatGPT's error today and never as a recorded answer: its success readers need `feedback`,
`resumed` or `summary`, which no refusal carries, so a refused write is unknown (then its
recheck) and a refused read is unreadable; the one refusal it takes as success is a finish
refused `session_finished` with a finished snapshot, which it shows as ended, and the session
has ended.

## Scopes and consent

Under `ACADEMY_PRACTICE_SCOPES=on` a separate `practiceScopes` list joins the provider's
`scopes`; `MCP_AUTH_INVARIANTS.scopes` (`mcp-auth.mjs:49`), `scopes_supported` and the default
registration scopes stay baseline, so PRM, the 401 challenge and operator `specDigest`s are
unchanged. The bearer verifier keeps `progress.read` as its SQL scope.

One better-auth before-hook runs the pilot-pair and phase checks at four points: authorize
(`/oauth2/authorize`, which also fills a missing `scope` with the baseline), consent continuation
(`/oauth2/consent`, `/oauth2/continue`), code issue and refresh (`/oauth2/token`, Amendment 3).
PR2 confirms each point against the provider source.

Step-up: an eligible request without a required scope gets the HTTP 403 `insufficient_scope`
challenge with the union of baseline, consented and required scopes. Whether a host steps up is
unverified (acceptance R-stepup); if not, the operator sets the consent fallback (O4, R16).

**Amendment of 2026-12-12 (one consent for read and write).** Under R16 as written, a host that
connected in the write phase saw a consent page with the read scope only, and got
`academy:practice.write` only by connecting and allowing a second time, because write was added
only once the stored consent already held read. Claude showed this on 2026-12-12. The owner judged
two Allow clicks for one connection unacceptable. Superseding text for R16:

- R16. WHILE `ACADEMY_MCP_PRACTICE_CONSENT_FALLBACK` is exactly `on` THE SYSTEM SHALL, for the
  pilot pair only, add `academy:practice.read` to the consent request inside the window, and
  `academy:practice.write` to the same request WHEN the write phase is effective.

R15 is unchanged and still holds: the consent page names each scope with its own label and copy,
and no practice scope is granted without it. Nothing changes outside the pilot pair, its window
and its phases, for `prompt=none`, or for the re-run after the consent page. The fallback no
longer reads the stored consent. Implementation: mctlhq/mctl-academy#904.

The consent page hides Allow on an unknown scope (`OAuthConsentView.vue:47,245`) until PR2 adds
labels to `SCOPE_LABELS` (`oauthConsent.ts:9-11`).
A narrowed consent revokes the pair (`migrations/1755300000000_oauth-revocation.mjs:141-151`).

## Write path

The service gains two optional hooks; the web adapter passes neither and behaves as today.

- `authorizeWrite(tx)` runs inside each write transaction after `lockUserRow`
  (`store.mjs:253-256`) and before the first session row lock. The MCP adapter runs `SELECT
  academy_oauth_lock_consent($user, $client, $scopes)` with `$scopes` the write tools' required
  set `["academy:progress.read","academy:practice.read","academy:practice.write"]`, never the
  token's scopes, so a consent narrowed in another transaction fails; then it re-reads the token
  row. Any failure rolls back as `invalid_token`. Lock order: learner advisory lock, `user` row, `oauthClient` row, the pair
  advisory lock, `oauthConsent` rows, session rows, written rows.
- `gate(tx, { session, items, replayed })` runs after the session and its items are read, before
  any projection or write, on get, results, start (replay, resume, create), submit and finish. The
  MCP adapter runs the content gate in it, and on a non-replayed submit the view receipt check.

`client_id` exists (`migrations/1755900000000_practice-sessions.mjs:111`) but nothing writes it
(`store.mjs:717-729`); PR1 adds it, making `PRIVACY.md:18` ("and which app") true.

View receipt: `_meta["ai.mctl.academy/viewReceipt"]` on get, start and submit results, format
`<expiry ms base36>.<base64url MAC>`, at most 256 characters (the view drops longer ones). The MAC
is HMAC-SHA-256 with a 32-byte key derived by HKDF-SHA-256 from `BETTER_AUTH_SECRET` (empty salt,
info `mctl-academy/session/view-receipt/v1`) over the canonical JSON of user, client, session id,
session version, position, question revision and the expiry (15 minutes ahead). It shows only
that the caller held that result's `_meta`; it proves no gesture.

## Content gate and allowlist

```yaml
# content/mcp-pilot-allowlist.yaml
schema_version: 1
course: agentic-ai-builder
questions:            # 0 to 30 entries; the pilot needs the owner-approved 30
  - id: q-xxxxxxxxxxxx
    disclosure: sha256:<64 hex>
```

The disclosure digest is SHA-256 of `canonicalJson` (`question-bank.mjs:69-99`) over
`{ id, stem, options: [{ id, text, correct, explanation }], sources: [{ title, url }] }` in
bundle order, excerpts dropped. One function in `shared/` computes it for the lint and the
server; a fixture test pins one digest as a literal.

The server compares the listed digest with the current fields on every call, so a changed field
refuses that question at once (R22, R23). The lint fails on a stale digest, so the PR that edits a
listed question also unlists it. Re-listing is a new permission (owner comment on #746).

The lint accepts 0 to 30 unique ids of the course; the server loads the file at boot as
`missing` (ENOENT only), `invalid` (any other read error or bad content) or `loaded` (1 to 30
entries), and only `loaded` allows the read phase. MCP starts draw `min(size, eligible)` items
through a candidate filter equal to the gate's per-item predicate, and an empty pool answers the
existing `no_eligible_questions`; a web session
holding an unlisted item is refused in the card with `content_not_permitted`.

## Deploy-time values

All are read at boot; the window is evaluated per request from the clock.

| Name | Where | Format | Missing | Malformed or out of range |
| --- | --- | --- | --- | --- |
| `ACADEMY_PRACTICE_SCOPES` | env | exactly `on` | latch off | latch off |
| `ACADEMY_MCP_SESSION_READ` | env | exactly `on` | pilot off | pilot off |
| `ACADEMY_MCP_SESSION_WRITE` | env | exactly `on` | writes off | writes off |
| `ACADEMY_MCP_PRACTICE_CONSENT_FALLBACK` | env | exactly `on` | fallback off | fallback off |
| `ACADEMY_MCP_PILOT_START` (D) | env | `YYYY-MM-DD`, a real date, not before 2026-12-09 | pilot off | pilot off |
| `ACADEMY_MCP_PILOT_WRITE_FROM` (W) | env | `YYYY-MM-DD`, D <= W <= D+29 | writes off | pilot off |
| `ACADEMY_MCP_PILOT_CLAUDE_FROM` (C) | env | `YYYY-MM-DD`, D < C <= D+29 | ChatGPT only | pilot off |
| `ACADEMY_MCP_PILOT_USER` | Vault | non-empty, at most 128 characters, no whitespace or comma | pilot off | pilot off |
| `ACADEMY_MCP_PILOT_CLIENT` | Vault | absolute `https` URL, no userinfo, origin exactly `https://chatgpt.com` or `https://claude.ai` and in `cimdTrustedOrigins` | pilot off | pilot off |
| `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` | Vault | one or more ids joined by `,`, each by the `ACADEMY_MCP_PILOT_USER` rule, no empty element | no one | no one |

The client id is a URL, so it goes through Vault (plain env values drop anything containing
`:`). A `claude.ai` client with C unset is `invalid`. The global `ACADEMY_WEB_PRACTICE_SESSIONS`
stays off; the per-account list is how the owner's web uses sessions. A Vault value's boot state
reads `missing (unset or not synced)`; activation checks the ExternalSecret sync first. "Pilot off" means no
eligible request and no practice scope; a redeploy that drops values is safe.

Date parsing: match `^\d{4}-\d{2}-\d{2}$`, compute `Date.UTC(y, m - 1, d)`, and require that
`new Date(ms).toISOString().slice(0, 10)` equals the input (rejects `2026-02-30`). With
`DAY = 86_400_000` and `start(X) = Date.UTC(X)`:

- window: `start(D) <= now < start(D) + 30 * DAY`;
- allowed host: `chatgpt.com` while `now < start(C)` (or always, if C is unset), `claude.ai` while
  `now >= start(C)`; the client's origin must equal the allowed host;
- read phase: latch and READ on, session service and personal MCP mounted, list `loaded`, all
  values valid, inside the window (a missing mount is logged at boot as a pilot-off state);
- write phase: read phase, WRITE on, W set and `now >= start(W)`.

Example: D = 2027-01-04 gives 2027-01-04T00:00:00.000Z inclusive to 2027-02-03T00:00:00.000Z
exclusive (last instant inside: 2027-02-02T23:59:59.999Z).

**Amendment of 2026-12-12 (Claude added alongside ChatGPT, not swapped in).** The owner decided
that C adds Claude to the pilot instead of replacing ChatGPT with it: switching hosts at C would
cut the working ChatGPT pilot off for the rest of the window. Superseding text, for the allowed
host rule above and for "after it to Claude" in D2-P and D3-P:

- allowed hosts: `chatgpt.com` for the whole window; `claude.ai` as well while
  `now >= start(C)`, and never if C is unset;
- a new optional Vault value, `ACADEMY_MCP_PILOT_CLAUDE_CLIENT`, holds one exact `claude.ai`
  client id by the `ACADEMY_MCP_PILOT_CLIENT` rule. If it is missing, there is no second client.
  If it is malformed, not on `claude.ai`, or set without C, it is invalid and the pilot is off;
- the pilot pair: the token's user id equals `ACADEMY_MCP_PILOT_USER`, and its client id exactly
  equals one of the configured client ids whose origin is an allowed host at that instant,
  inside the window;
- unchanged: one user, one window, no wildcard. A `claude.ai` id in `ACADEMY_MCP_PILOT_CLIENT`
  is still the pilot's only from C.

Activation of C still needs its own owner yes on #746. It also needs the Claude client id in
Vault, the `secretKey`/`property` mapping for `ACADEMY_MCP_PILOT_CLAUDE_CLIENT` in
`services/labs/mctl-academy/values.yaml`, and `ACADEMY_MCP_PILOT_CLAUDE_FROM`. Implementation:
mctlhq/mctl-academy#901.

## Trust boundary and accepted risks

Under decision T:
1. A deploy-access holder can retarget the pilot, move the dates or re-list a question. Out of
   scope by T; the activation record and the boot log of value states make it visible.
2. Nothing proves a human chose a recorded answer (O1).
3. Text sent to a host stays under the host's terms; Academy cannot delete it (O2).
4. The host model can read the stem and options in `structuredContent` before the answer.
5. A refused authorize or refresh (R14) rejects the whole request: a host that keeps asking for
   practice scopes after the window loses progress reads until it asks without them.

## Activation record

Before setting each value that starts or changes the pilot, the owner records it on #746 like a
GO: D and the list commit, W, C, the web switch for the owner's account, and the end; no id,
login or email. The server reads none of it.

## Erasure and privacy

Pilot attempts are ordinary attempts; nothing removes them selectively. `answered_via` and the
client id persist until Clear history, account deletion or the opportunistic purge
(`PRIVACY.md:18`), plus about 14 days of backups. Disconnect keeps sessions (A4 D10).
`PRIVACY.md:16` (purpose) and `:64-65` are false for a practice grant; PR2 needs the owner's new wording, including
that a write grant lets the app record answers.

## Rollout and rollback

1. Release PR1 to PR4, all flags off; the latch release is the rollback floor (A4 D11).
2. The owner approves the 30 ids; PR6 merges the list and is released; the boot log shows it
   `loaded`.
3. Activation comment (D); set D, the Vault user and client, and
   `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` to the owner's account (Vault); latch and READ on;
   acceptance R.
4. Release PR5 with WRITE off; activation comment (W); set W; WRITE on; acceptances W and R-card.
5. Activation comment (C); on day C (earlier would end ChatGPT at the deploy) set C and the
   Claude client; disconnect ChatGPT, connect Claude; acceptances R, W and R-card again.
6. At D+30 everything stops by itself; then flags off, `revoke-practice`, and the Vault user,
   client and `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` cleared.

Emergency, fastest first: disconnect in Connected apps; WRITE off; READ off; `ACADEMY_MCP_CIMD`
off. Never go below the floor without revoking practice grants. Recorded attempts and text already
sent cannot be rolled back.

PR #838 is superseded; its gaps are closed by "Amendments to A4".

## Owner items still open

`PRIVACY.md` and consent wording (before PR2); the 30 ids (before PR6); each activation (D, W, C).
The definition of done for `a4-mcp` is proposed in `tasks.md` and confirmed by the GO. A5-D5 is
A5's own; nothing in `a4-mcp` waits for it.
