# Tasks: issue-746-academy-a4-mcp-practice-pilot

HOLD. Nothing below starts before Gate 0; this file authorizes no deploy, flag, scope, client,
account or host action.

"Fails with its control reverted" means: the PR shows the test red with the named control
removed or mutated, then green with it restored. Every new test file is added to `test:server` or
`test:content` in `package.json` in the PR that creates it.

## Gate 0

- [ ] 0.1 Independent review of this proposal; P1/P2 resolved.
- [ ] 0.2 Owner GO on #746 bound to a fresh content digest of this directory. The GO comment also
  records decisions T and WIN (`requirements.md`), so D2-P and D3-P take effect only through it.
- [ ] 0.3 Manifest dependency `a4` (#707) done, checked on GitHub. The mctlhq/.github change that
  adds `a4-mcp` to `a5.dependsOn` (O5) merges with or after 0.2, never before.

## PR plan

- **PR1** service hooks (`authorizeWrite`, `gate`, candidate filter), `clientId` on
  `answerItem`; no web change. T10.
- **PR2** scopes and consent: latch, four-point hook, fallback flag, labels and copy,
  `PRIVACY.md` (owner wording), `scripts/oauth-client.mjs revoke-practice`: it removes both
  practice scopes from every consent row that holds one, which revokes those pairs' tokens through
  the narrowing trigger, and prints the count; dry run by default. T5, T6, T7, T16.
- **PR3** pilot config and reads: value parsing, window and host, pilot-pair check, builders and
  mount order, get and results, view moved into `server/`, MCP projection, allowlist loader,
  digest and lint rule, `content` templates, timing line; the production-unchanged test is
  rewritten for non-eligible byte identity, not deleted. T1-T4, T11, T12 (reads), T13 (reads), T15.
- **PR4** per-account web switch. T14.
- **PR5** writes: three app-only tools behind WRITE, consent lock, token re-check, view receipts;
  submit p95 at or below 200 ms through the real handler. T8, T9, T12 (writes), T13 (writes).
- **PR6** the 30 approved ids, and a `LEGAL.md` and `content/LICENSE` note naming D3-P without
  dates or account identifiers. T11 (lint on the real list).

## Tests (each fails with its control reverted)

- T1 Window boundary, D = 2027-01-04: off at 2027-01-03T23:59:59.999Z; on at
  2027-01-04T00:00:00.000Z; on at 2027-02-02T23:59:59.999Z; off at 2027-02-03T00:00:00.000Z. The
  same instants around `start(W)` and `start(C)` (ChatGPT client until `start(C)` exclusive,
  Claude client from it). Controls: end at `start(D) + 31 * DAY`; `<=` for the end; `>` instead
  of `>=` for W and C.
- T2 Fail-closed parsing: each row of the deploy-time table, missing and each malformed or
  out-of-range form (impossible dates, bounds of W and C, a `claude.ai` client with C unset, bad
  user and client forms, flags not exactly `on`), each list failure of R26, and READ on with
  `ACADEMY_SESSIONS` or `ACADEMY_MCP_AUTH` off; each asserts no eligible request, no practice
  scope and the boot state. Control: a parser that falls back to a default (dates: `Date.parse`).
- T3 Byte identity with the baseline build in both protocol eras, for another user, for the pilot
  user on another client, and for the pilot pair outside the window. Control: pick the eligible
  builder for every authenticated request.
- T4 Per-call checks: consent narrowed, revoked or expired, or the window ending, between two
  calls of one connection refuses the second and unlists the tools. Controls: compute the phase at
  boot; cache the effective scopes per connection.
- T5 No practice scope at any of the four hook points for another user, another client, or the
  pilot pair outside the phase; such an authorize or refresh fails as a whole with `invalid_scope`,
  consent unchanged.
  `revoke-practice` changes nothing in dry run and, applied, removes the practice scopes from a
  seeded consent, revokes its token and reports 1. Controls: per point, skip the pilot-pair check;
  a `revoke-practice` that matches no row.
- T6 AS metadata, PRM, the 401 challenge and operator rows byte-identical with the latch on and
  off; authorize without `scope` yields the baseline. Control: add the practice scopes to
  `MCP_AUTH_INVARIANTS.scopes`.
- T7 Consent fallback: off gives the baseline; on adds `practice.read` in the read phase only, and
  `practice.write` only after a stored read grant and in the write phase. Control: add
  `practice.write` without the stored-read check.
- T8 Consent lock: a concurrent revoke, narrowing to read only, deletion or clear-history during
  a write records nothing and does not deadlock; an access token revoked through `/oauth2/revoke`
  between the bearer check and the write, consent intact, gives `invalid_token`, nothing recorded.
  Controls: lock with the token's scopes; run `authorizeWrite` after the session lock; skip the
  token re-read.
- T9 A missing, forged, foreign (any bound field) or expired receipt gives `stale_item` with a
  fresh receipt; an exact replay returns the recorded result.
  Control: skip the receipt check.
- T10 `answered_via = 'mcp'` and the client id stored over MCP; web stores `client_id` null.
  Control: drop `clientId` from `answerItem`.
- T11 Content gate: a session holding an unlisted or stale-digest item gets
  `content_not_permitted` with no bank text and no write; MCP starts never draw them; no excerpt,
  key or explanation before the answer in any field; the fixture digest equals a pinned literal;
  the lint fails on a stale digest. Controls:
  drop the digest comparison; keep `excerpt` in the projection.
- T12 Mock: every tool reaching a mock session by id or resume answers `mode_not_available`;
  `mode: mock_exam` is a schema error. Runs with the mock policy on (`ACADEMY_MOCK_SESSIONS=on`).
  Control: pass channel `web` from the adapter.
- T13 Visibility and annotations of the five tools equal the table in `design.md`; every
  `content` matches its template; `answerable` is absent in the read phase and in the write phase
  without `practice.write` in the effective scopes, else `true`; the course key is on get (also
  `not_found`), start and submit. Controls: make results model-visible; put the payload JSON in
  `content`; always emit `answerable`; ignore scopes for `answerable`; omit the course key.
- T14 Web switch: a listed user gets `webPracticeSessions: true` with `no-store`; unlisted,
  signed-out, empty and malformed answers equal the baseline, also with the session store failing
  and the list unset; with the list valid and non-empty and the lookup throwing, 503.
  Controls: answer true to every signed-in user; return the baseline body when the lookup throws.
- T15 No log line the pilot adds carries a learner id, client id, argument, question, answer, receipt or token.
  Control: add the learner id to the timing line.
- T16 Privacy parity: consent copy and `PRIVACY.md` both state the practice-grant terms of R30.
  Control: remove the practice paragraph from `PRIVACY.md`.

## Acceptance (the owner's account; ChatGPT, then Claude)

- R (read, step 3): re-authorization shows `practice.read` as new; the tool list; the model
  cannot call results; another account sees today's tool list; with a web practice session of the
  course started first, the tool result carries `error.code: content_not_permitted`, no snapshot
  or bank text, and the card shows its generic error. R-stepup records whether the host steps up from the 403.
- R-card (after the first MCP start of W, WRITE then off): the card shows a listed stem and
  options, no excerpt, and no key before the answer.
- W (write): first, re-authorization (step-up or fallback, as recorded) shows `practice.write`
  as new with its own label, and the token holds it before the first start. Then end any active web practice session of the course (it holds unlisted items,
  so an MCP start would resume it and be refused) and check that the owner's `remaining` pool of
  listed items is non-empty; MCP starts use A4's defaults (`remaining`, size 10). Then start,
  answer, feedback and next question with no model call; finish and open results; the web shows
  the attempt and continues the same session; a duplicate submit gives one attempt; after
  disconnect a submit is refused; asking the model to answer records nothing; WRITE off and the
  card cannot answer; a per-submit approval prompt fails. Latency: host p95 (click to rendered
  feedback, timed on the owner's browser) at or below 1 s over every submit the pool allows, at
  least 20 (incorrect answers keep items in `remaining`); the server p95 from the timing line's
  `ms` is reported too; PR5's 200 ms gate stays the real latency gate.
- End: the day after the window, the tools are unlisted without any operator action, and
  re-authorization without practice scopes restores progress reads.

## Later and not authorized

Each needs its own owner action after Gate 0: the owner items of `design.md`; the consent
fallback flag (only after R-stepup); any re-listed or added question; anything beyond the pilot's
account, client, host, course, mode or window; publication (#824); closing #746 or #708.

Proposed, confirmed by the GO: `a4-mcp` is done when R, R-card and W pass on each host used (ChatGPT, then
Claude if C is set), End passes on the last host, and the owner closes #746 with that record.
