# Tasks: issue-746-academy-a4-mcp-practice-pilot

HOLD. Nothing below starts before Gate 0; this file authorizes no deploy, flag, scope, client,
account or host action.

"Fails with its control reverted" means: the PR shows the test red with the named control
removed or mutated, then green with it restored. Every new test file is added to `test:server` or
`test:content` in `package.json` in the PR that creates it.

## Gate 0

- [ ] 0.1 Independent review of this proposal; P1/P2 resolved.
- [ ] 0.2 Owner GO on #746 bound to a fresh content digest of this directory. The GO comment also
  records decisions T and W (`requirements.md`), so D2-P and D3-P take effect only through it.
- [ ] 0.3 Manifest dependency `a4` (#707) done, checked on GitHub. The mctlhq/.github change that
  adds `a4-mcp` to `a5.dependsOn` (O5) merges with or after 0.2, never before.

## PR plan

- **PR1** service hooks (`authorizeWrite`, `gate`, candidate filter), `clientId` on
  `answerItem`, no post-start purge for `mcp`; no web change. T10.
- **PR2** scopes and consent: latch, four-point hook, fallback flag, labels and copy,
  `PRIVACY.md` (owner wording), `scripts/oauth-client.mjs revoke-practice` (dry run by default).
  T5, T6, T7, T16.
- **PR3** pilot config and reads: value parsing, window and host, pilot-pair check, builders and
  mount order, get and results, view moved into `server/`, MCP projection, allowlist loader,
  digest and lint rule, `content` templates, timing line; the production-unchanged test is
  rewritten for non-eligible byte identity, not deleted. T1-T4, T11-T13 (reads), T15.
- **PR4** per-account web switch. T14.
- **PR5** writes: three app-only tools behind WRITE, consent lock, token re-check, view receipts;
  submit p95 at or below 200 ms through the real handler. T8, T9, T12, T13 (writes).
- **PR6** the 30 approved ids, and a `LEGAL.md` and `content/LICENSE` note naming D3-P without
  dates or account identifiers. T11 (lint on the real list).

## Tests (each fails with its control reverted)

- T1 Window boundary, D = 2027-01-04: off at 2027-01-03T23:59:59.999Z; on at
  2027-01-04T00:00:00.000Z; on at 2027-02-02T23:59:59.999Z; off at 2027-02-03T00:00:00.000Z. The
  same four instants for W (off before `start(W)`, on from it, off at the window end) and for C
  (ChatGPT client eligible until `start(C)` exclusive, Claude client from it; two configurations,
one per client). Control: compute
  the end as `start(D) + 31 * DAY`, then as `<=` instead of `<`; compare `now > start(W)` and
  `now > start(C)` instead of `>=`; each must go red.
- T2 Fail-closed parsing, one case each, all asserting no eligible request, no practice scope and
  the boot state: D missing (`unset`); D `2027-1-04`, `2027-02-30`, `2026-12-08`, `""`, with
  trailing space (`invalid`); W before D, W equal to D+30, W malformed (pilot off); W missing
  (reads on, writes off); C equal to D, C equal to D+30, C malformed (pilot off); C missing
  (ChatGPT only); C missing with a `claude.ai` client (`invalid`); user empty, with whitespace, with a comma, 129 characters; client not a URL,
  `http://chatgpt.com/...`, with userinfo, on `https://chatgpt.com.evil.example`, on
  `https://grok.com`; READ `ON`, `true`, `on ` (off); list missing, unparsable, other course,
  duplicate id, 0 entries, 31 entries, unreadable (`invalid`); READ on with `ACADEMY_SESSIONS` off;
READ on with `ACADEMY_MCP_AUTH` off. Control: a parser
  that falls back to a default instead of off (for dates: accept `Date.parse` output); must go red.
- T3 Byte identity with the baseline build in both protocol eras, for another user, for the pilot
  user on another client, and for the pilot pair outside the window. Control: pick the eligible
  builder for every authenticated request.
- T4 Per-call checks: a token whose consent is narrowed, revoked or expired between two calls is
  refused on the second; the window end between two calls of one connection unlists the tools on
  the next `tools/list` and refuses a direct call. Controls: compute the phase at boot; cache the
effective scopes per connection.
- T5 No practice scope at authorize, consent continuation, code issue or refresh for a non-pilot
  user, the pilot user on another client, or the pilot pair outside the phase; a refresh carrying
  a scope no longer allowed fails with `invalid_scope` and leaves the consent row unchanged.
  Control, per point: skip the pilot-pair check.
- T6 AS metadata, PRM, the 401 challenge and operator rows byte-identical with the latch on and
  off; authorize without `scope` yields the baseline. Control: add the practice scopes to
  `MCP_AUTH_INVARIANTS.scopes`.
- T7 Consent fallback: off gives the baseline; on adds `practice.read` in the read phase only, and
  `practice.write` only after a stored read grant and in the write phase. Control: add
  `practice.write` without the stored-read check.
- T8 Consent lock: revoke held in another transaction, consent narrowed to read only, deletion and
  clear-history during a write; nothing is recorded; no deadlock against a concurrent revoke.
  Controls: lock with the token's scopes; run `authorizeWrite` after the session lock.
- T9 View receipt missing, forged, foreign (user, client, session, version, position, revision) or
  expired gives `stale_item` with a fresh receipt; an exact replay returns the recorded result.
  Control: skip the receipt check.
- T10 `answered_via = 'mcp'` and the client id stored over MCP; web stores `client_id` null; a
  refused MCP start deletes no row. Controls: drop `clientId` from `answerItem`; keep the purge for
  `mcp`.
- T11 Content gate: an unlisted item, an item whose listed digest is stale, and a session holding
  either get `content_not_permitted` with no bank text and no write; MCP starts never draw them;
  no excerpt and no key or explanation before the answer, over `content`, `structuredContent` and
  `_meta`; the fixture digest equals a pinned literal; the lint fails on a stale digest. Controls:
  drop the digest comparison; keep `excerpt` in the projection.
- T12 Mock: every tool reaching a mock session by id or resume answers `mode_not_available`;
  `mode: mock_exam` is a schema error. Control: pass channel `web` from the adapter.
- T13 Visibility and annotations of the five tools equal the table in `design.md`; every
  `content` matches its template; `answerable` is absent in the read phase and `true` in the
  write phase; the course key is on get (also `not_found`), start and submit. Controls: make
  results model-visible; put the payload JSON in `content`; always emit `answerable`; omit the
  course key (the card cannot start from `not_found`).
- T14 Web switch: a listed user gets `webPracticeSessions: true` with `no-store`; unlisted,
  signed-out, empty and malformed answers equal the baseline; with the list unset and the session
  store failing, the answer is the baseline; with a listed user and the lookup throwing, 503.
  Controls: answer true to every signed-in user; return the baseline body when the lookup throws.
- T15 No log line carries a learner id, client id, argument, question, answer, receipt or token.
  Control: add the learner id to the timing line.
- T16 Privacy parity: consent copy and `PRIVACY.md` both state the practice-grant terms of R30.
  Control: remove the practice paragraph from `PRIVACY.md`.

## Acceptance (the owner's account; ChatGPT, then Claude)

- R (read, step 3): re-authorization shows `practice.read` as new; the tool list; the model
  cannot call results; another account sees today's tool list; the card on a web session shows
  only `content_not_permitted`. R1 records whether the host steps up from the 403 challenge.
- R-card (after the first MCP start of W, WRITE then off): the card shows a listed stem and
  options, no excerpt, and no key before the answer.
- W (write): first end any active web practice session of the course (it holds unlisted items,
  so an MCP start would resume it and be refused); then start, answer, feedback and next question
  with no model call, using filter `all` over several sessions; the web shows the attempt and continues the same session;
  a duplicate submit gives one attempt; after disconnect a
  submit is refused; asking the model to answer records nothing; WRITE off and the card cannot
  answer; host p95 at or below 1 s over at least 100 submits; a per-submit approval prompt fails.
- End: the day after the window, the tools are unlisted without any operator action.

## Later and not authorized

Each needs its own owner action after Gate 0: the owner items of `design.md`; the consent
fallback flag (only after R1); any re-listed or added question; anything beyond the pilot's
account, client, host, course, mode or window; publication (#824); closing #746 or #708.

`a4-mcp` is done when acceptances R, W and End pass on both hosts (on ChatGPT only if C is never
set) and the owner closes #746 with that record.
