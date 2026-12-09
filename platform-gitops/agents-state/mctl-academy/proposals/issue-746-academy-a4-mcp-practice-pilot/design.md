# Design: issue-746-academy-a4-mcp-practice-pilot

Pinned: mctl-academy `9259ca5ab807b4d59e382ec834a1da2a9b59b27a` (release 0.1.147). A4 is the
issue-707 proposal; its decisions are written "A4 D1" and so on. Nothing here is built.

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

1. **A4 D5**, issue-707 `design.md:1192`. Old: "CIMD rows all or none: all, read scope only, after
   the floor; operator rows by explicit per-client update with a new `specDigest`, never bulk".
   New: "CIMD rows: `clientRegistrationAllowedScopes` = `academy:practice.read` and
   `academy:practice.write`, after the floor. The server grants a practice scope only to the
   pilot pair of #746, checked at authorize, consent continuation, code issue and refresh. For the
   pilot pair only, the consent-request fallback of #746 may add the practice scopes to the
   consent request. Operator rows get no practice scope; their `scopes` and `specDigest` stay
   unchanged."
2. **A4 D1**, `design.md:1188`, and the scope table rows at `design.md:344-345`. Old: "Create only
   `academy:practice.read` now"; "the scope is not created". New: "Create `academy:practice.read`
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

A4 D4 ("Advertise practice scopes only in the per-tool 403") is unchanged: the fallback adds
scopes to the pilot pair's consent request, which advertises nothing. No tool-result challenge
is added.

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

Three builders (not eligible, which is today's; eligible read; eligible read and write) are
prebuilt at boot and one is picked per request after the bearer check. `mountPersonalMcp` runs
before the session service exists (`server/app.mjs:157` versus `:215`), so it moves after it.

View 1.0.0 moves byte for byte from `tests/session-app/session-widget.html` into
`server/academy/session/` with its pin. It sends `viewReceipt` on submit only (`:634`). It knows
neither `content_not_permitted` nor `mode_not_available` and shows them as a generic refusal;
that is accepted for the pilot. The current projection carries source excerpts
(`policy.mjs:1291`), so an MCP projection is added that drops them and withholds the key and
explanations before the answer. `content` is one fixed template per tool, filled only with
numbers, the session status and an error code. `structuredContent` carries the stem and options,
which the host model can read; they are permitted fields.

## Scopes and consent

Under `ACADEMY_PRACTICE_SCOPES=on`: `MCP_AUTH_INVARIANTS.scopes` (`mcp-auth.mjs:49`) stays the
baseline, so PRM, the 401 challenge and every operator row's `specDigest` stay unchanged; a
separate `practiceScopes` list joins the provider's `scopes`; `scopes_supported` and the default
registration scopes stay baseline; the allowed registration scopes are the two practice scopes
(amended A4 D5). The bearer verifier keeps `progress.read` as its SQL scope; per-tool checks use
the token's scopes intersected with the consent row.

One better-auth before-hook runs the pilot-pair and phase checks at four points: authorize
(`/oauth2/authorize`, which also fills a missing `scope` with the baseline), consent continuation
(`/oauth2/consent`, `/oauth2/continue`), code issue and refresh (`/oauth2/token`). A refused
refresh answers `invalid_scope` and touches no consent row; the learner reconnects and gets the
baseline. PR2 confirms each hook point against the provider source.

Step-up: an eligible request without a required scope gets the HTTP 403 `insufficient_scope`
challenge with the union of baseline, consented and required scopes. Whether ChatGPT or Claude
steps up from it is not verified; acceptance R1 checks it. If it does not, the operator sets
`ACADEMY_MCP_PRACTICE_CONSENT_FALLBACK=on` (O4), which adds the practice scopes to the pilot
pair's consent request as in R16. The consent screen still names them.

The consent page knows two labels (`oauthConsent.ts:9-11`) and hides Allow on an unknown scope,
so practice scopes fail closed until PR2 adds labels and copy. A narrowed consent revokes the pair
(`academy_oauth_consent_narrowed`, `migrations/1755300000000_oauth-revocation.mjs:141-151`).

## Write path

The service gains two optional hooks; the web adapter passes neither and behaves as today.

- `authorizeWrite(tx)` runs inside each write transaction after `lockUserRow`
  (`store.mjs:253-256`) and before the first session row lock. The MCP adapter runs `SELECT
  academy_oauth_lock_consent($user, $client, $scopes)` with `$scopes` the write tools' required
  set `["academy:progress.read","academy:practice.read","academy:practice.write"]`, never the
  token's scopes, so a consent narrowed in another transaction fails; then it re-reads the token
  row (revoked, expiry, resource, client disabled, scopes). Any failure rolls back as
  `invalid_token`. Lock order: learner advisory lock, `user` row, `oauthClient` row, the pair
  advisory lock, `oauthConsent` rows, session rows, written rows.
- `gate(tx, { session, items, replayed })` runs after the session and its items are read, before
  any projection or write, on get, results, start (replay, resume, create), submit and finish. The
  MCP adapter runs the content gate in it, and on a non-replayed submit the view receipt check.

`client_id`: the column exists (`migrations/1755900000000_practice-sessions.mjs:111`) but no
session code writes it and `store.answerItem` (`store.mjs:717-729`) takes none. PR1 adds it, which
also makes `PRIVACY.md:18` ("and which app") true.

A start purges stale rows after its own transaction, also when refused inside it; PR1 turns that
off for channel `mcp`, so a refused MCP start deletes nothing.

View receipt: `_meta["ai.mctl.academy/viewReceipt"]` on get, start and submit results;
base64url HMAC-SHA-256 with a 32-byte key derived by HKDF-SHA-256 from `BETTER_AUTH_SECRET` (empty
salt, info `mctl-academy/session/view-receipt/v1`), over user, client, session id, session
version, position, question revision and an expiry 15 minutes ahead. It shows only that the
caller held that result's `_meta`; it proves no gesture.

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

Per-question invalidation: the server compares the listed digest with the current fields on every
call, so a change to a listed field refuses that question at once (R23, R24). The lint fails when a
listed question's digest is stale, so the PR that edits a listed question removes it from the list
in the same change. Re-listing a changed question is a new permission (owner comment on #746).

The lint accepts 0 to 30 unique ids of the course. The server loads the file at boot as
`missing`, `invalid` or `loaded` (1 to 30 entries); anything but `loaded` keeps the read phase
off. MCP starts of the pilot user draw only through a candidate filter equal to the gate's
per-item predicate; web starts are unchanged, and a web session holding an unlisted item is
refused in the card with `content_not_permitted`.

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
| `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` | Vault | comma-separated user ids | no one | no one |

The client id is a URL, so it goes through Vault: plain env values drop anything containing `:`.
"Pilot off" means no request is eligible, no practice scope is granted, and the boot log prints
each pilot value as `unset`, `invalid` or `set` without the value. A redeploy that drops env
values turns the pilot off, which is the safe direction.

Date parsing: match `^\d{4}-\d{2}-\d{2}$`, compute `Date.UTC(y, m - 1, d)`, and require that
`new Date(ms).toISOString().slice(0, 10)` equals the input (rejects `2026-02-30`). With
`DAY = 86_400_000` and `start(X) = Date.UTC(X)`:

- window: `start(D) <= now < start(D) + 30 * DAY`;
- allowed host: `chatgpt.com` while `now < start(C)` (or always, if C is unset), `claude.ai` while
  `now >= start(C)`; the client's origin must equal the allowed host;
- read phase: latch and READ on, list `loaded`, all values valid, inside the window;
- write phase: read phase, WRITE on, W set and `now >= start(W)`.

Example: D = 2027-01-04 gives the window 2027-01-04T00:00:00.000Z inclusive to
2027-02-03T00:00:00.000Z exclusive. UTC has no daylight saving, so `30 * DAY` is exact. Server
clock skew of seconds is accepted.

## Trust boundary and accepted risks

Decision T: deploy access is the trusted boundary. The server enforces every limit from deploy-time
values and fails closed; it does not defend against those who set them.

Accepted risks:
1. A deploy-access holder can point the pilot at another account or client, move the dates,
   re-list a changed question or restore a reverted one. Out of scope by T. Detection: the
   activation record on #746 and the boot log of pilot value states.
2. Nothing proves a human chose a recorded answer (O1).
3. Text sent to a host stays under the host's terms; Academy cannot delete it (O2).
4. CIMD rows of all eight trusted origins may name the practice scopes; a defect in the pilot-pair
   check is the residual, covered by T3 and T5.
5. The host model can read the stem and options in `structuredContent` before the answer.
6. A reverted field that matches its listed digest again restores disclosure; the lint rule and
   the same-PR removal convention make this a deliberate act, which T covers.

## Activation record

Before each value that starts or changes the pilot is set, the owner posts a comment on #746
stating it, like a GO: D and the list commit (read activation), W (write activation), C (the
Claude switch), and the end. No id, login or email goes into it. The server does not read these
comments.

## Erasure and privacy

Pilot attempts are ordinary attempts: clearing history or deleting the account removes them, and
nothing removes them selectively. `answered_via` and the client id persist until the
opportunistic session purge, at the earliest 90 days after the session ends (`PRIVACY.md:18`),
plus about 14 days of backups. Disconnect keeps sessions (A4 D10). `PRIVACY.md:65` ("It cannot
read your answers, the questions") is false for a practice grant; PR2 needs the owner's new
wording.

## Rollout and rollback

1. Release PR1 to PR4, all flags off; the latch release is the rollback floor (A4 D11).
2. The owner approves the 30 ids; PR6 merges the list.
3. Activation comment (D); set D and the Vault user and client; latch and READ on; acceptance R.
4. Release PR5 with WRITE off; activation comment (W); set W; WRITE on; acceptance W.
5. Activation comment (C); set C and the Claude client; disconnect ChatGPT, connect Claude;
   acceptances R and W again.
6. At D+30 everything stops by itself; then flags off, `revoke-practice`, Vault values cleared.

Emergency, fastest first: disconnect in Connected apps; WRITE off; READ off; `ACADEMY_MCP_CIMD`
off. Never go below the floor without revoking practice grants. Recorded attempts and text already
sent cannot be rolled back.

## What PR #838 got wrong

It names only A4 D5, although creating `practice.write` changes A4 D1 too; it assumes two CIMD
origins where the code trusts eight; it treats the web switch as a server gate; it schedules no
`LEGAL.md` note; it takes `PRIVACY.md:18` ("which app") as true while no code writes `client_id`;
it cites release 0.1.146.

## Owner items still open

The `PRIVACY.md` and consent wording (before PR2); approval of the 30 ids (before PR6); each
activation and its dates D, W and C; the real host pilot of A5 (A5-D5), which is A5's own: since
`a5` depends on `a4-mcp`, nothing in `a4-mcp` waits for it.
