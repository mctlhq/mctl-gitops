# Tasks: issue-746-academy-a4-mcp-host-surface

Proposal for issue #746 (work item `a4-mcp`), mctl-academy at `9a1b135` (0.1.146); later main is 0.1.147 with `server/` unchanged. It extends the section "Tracked by #746" of the A4 proposal and the A5 proposal. Status `proposed`; GO_RESEARCH only: nothing here approves implementation, a scope, a flag, a client registration or a deployment. The owner's decisions D2-P and D3-P (2026-12-09) are recorded on mctlhq/mctl-academy#746. The working copy with history is mctlhq/mctl-academy#838.

## Tasks

Nothing may start without GO_IMPLEMENTATION. Gates that stay: independent review, fresh
digest-bound owner approval of the proposal as published in mctl-gitops, CI, review, merge and
release. Every control test must be shown to fail with its control removed. T15 to T22 are the
A4 proposal's tests and keep their numbers.

### Gate 0

- [ ] 0.1 Owner decisions O1 to O5.
- [ ] 0.2 Publish this as the #746 proposal (or an amendment) in mctl-gitops, independent review,
      owner approval bound to its content digest. No DevLoop run unless the owner asks for one.

### PRs

| PR | Content | Needs | Tests |
| --- | --- | --- | --- |
| 1 | Service hooks, all inert unless passed: filtered candidates for history and planner, in-transaction content gate and token re-check, purge off for MCP; record `client_id` | gate 0 | web parity suites unchanged; hook order and rollback; a revoked MCP start deletes nothing |
| 2 | `ACADEMY_PRACTICE_SCOPES`, both scopes (write only if O1 = B), authorize hook with pilot check, consent labels, Connected apps, `PRIVACY.md` (owner approval), operator revoke command | O4 | T15, T16, T17; non-pilot account cannot obtain a practice scope |
| 3 | Adapter with `get` and `results`, view 1.0.0 in `server/`, content gate with empty list, eligibility, deadlines, trimmed results, timing line, per-learner limit; `ACADEMY_MCP_SESSION_READ`, `ACADEMY_MCP_PRACTICE_APP` | O2 shape | T18, T19, T20, T22; non-eligible byte-identical in both eras; channel `mcp` asserted; mock refused; no bank text in `content` |
| 4 | Per-account web practice switch | O3 | flag-off identity; only the pilot account sees `webPracticeSessions` |
| 5 | MCP latency bench with the real verifier on the 4-connection auth pool and the consent lock | none | T21 plus submit |
| 6 | `start`, `submit`, `finish`, receipts, `answerable`; `ACADEMY_MCP_SESSION_WRITE` | O1 = B | see below |
| 7 | Content list with approved ids and disclosure digests (separate PR, CODEOWNERS approval); needed for the read phase | O2 written permission | each id eligible and digest matches; a changed explanation is refused |

PR 6 tests: direct call without Apps; missing, malformed, forged, foreign and expired receipt; lost
success response then retry; the real view recovers from `stale_item`; consent lock against a held
revocation and against disconnect then reconnect; a denied item records nothing; expired deadline
with a live token; two clients and a web
tab on one session; duplicate submit gives one attempt; stale version writes nothing; learner A
cannot read or write learner B; account deletion and clear history during a call; write flag off
removes the tools; `tests/session-app-production-unchanged.test.mjs` is rewritten to assert
"unchanged with flags off or account not eligible", never deleted.

### Release order

Release after PR 2 is the rollback floor for scopes and must run on every pod before the first
practice grant. PRs 3, 4, 5 and 7 are enough for the read phase and release with all flags off. PR 6 is built only
if O1 = B. Activation is [rollout.md](rollout.md).

## Implementation plan

Status: **plan only.** No implementation, merge, flag, scope, client or host action starts without
a separate owner GO bound to this plan. The file and function names below are from `9a1b135`;
main has since moved to 0.1.147 without touching `server/`, view 1.0.0 or the harness (view 2.0.0
and its notes changed under the revised A8-D5; this plan does not touch them).

### Decisions as relayed on 2026-12-09

The coordinator reports that the owner accepted: D2-P (30 days, owner's account, one host), D3-P
(written permission for about 30 questions, term checked by the server), and items 3 to 5 (per-account
web switch; `practice.read` and `.write` with a fallback for hosts that cannot step up; publication
of this proposal in mctl-gitops and `a4-mcp` as a dependency of `a5`). That acceptance is not yet
written on #746. Before PR 1 starts it must be, in the owner's own words:

- the D2-P and D3-P texts of [decisions.md](decisions.md), with real dates;
- the question list of [pilot-question-candidates.md](pilot-question-candidates.md), approved
  through PR 7 (CODEOWNERS).

### Gate 0

| Step | Who | Note |
| --- | --- | --- |
| 0.1 Written decision comment on #746 | owner | as above; this plan then binds to it |
| 0.2 Proposal published in mctl-gitops, independent review, digest-bound approval | owner or lead | mctl-gitops is outside the lab's standing GitHub rules; the lab pushes there only with an explicit OK |
| 0.3 `a4-mcp` added to the dependencies of `a5` | owner | `mctlhq/.github` manifest change |
| 0.4 Pilot account and client | none from the owner | account by GitHub login, client by keyword (see design.md); a secret user id only if the login does not resolve |

### Order and parallelism

```
PR1 service hooks ----+
PR2 scopes + consent -+--> PR3 read adapter + view --> release, flags off --> Phase R (ChatGPT)
PR4 web switch -------+                                  |
PR7 content list (after the owner picks) ----------------+
PR5 latency bench (after PR3) -----------------------------> PR6 write tools --> release --> Phase W
```

PR 1, 2 and 4 touch different files and can run in two threads at once. PR 3 waits for 1 and 2. PR 5
follows PR 3. PR 6 waits for 1, 3, 5, a passed Phase R and the written D2-P. Work that Codex can draft
and a Claude thread then reviews: consent UI and labels (PR 2), the bench (PR 5), the test matrix
of each PR.

### PR 1: service hooks (inert)

Files: `server/academy/session/service.mjs`, `store.mjs`, tests.

- `createSessionService` options, all optional and absent by default:
  - `selectionBank(userId, courseId)` returns a filtered view of the bank; used for the history
    lookup (`service.mjs:412`) and the planner (`policy.mjs:1622`) together;
  - `gate({ items })` runs inside the transaction before any write or projection and throws
    `content_not_permitted` (new code, no snapshot, status 409 on the web table);
  - `guardWrite(client, userId)` runs after the user row lock (consent lock, token re-read);
  - per-call `{ purge: false }` for `start`.
- `answerItem` takes and stores `client_id`; the MCP adapter passes it, the web passes none.
- Web behaviour byte-identical with no option set: the existing parity and routes suites are the proof.

Tests: gate refusal changes no attempt, item or version (each write path); hook order against the
A4 lock order; a start refused by `guardWrite` runs no purge; `client_id` stored for `mcp` only.

### PR 2: scopes and consent

Files: `server/academy/mcp-auth.mjs` (invariants and `mcpAuthProviderOptions`), `server/auth.mjs`
(authorize before-hook beside the oauth plugins, `:395-407`), `client/src/services/oauthConsent.ts`,
`OAuthConsentView.vue`, `ConnectedAppsDialog.vue`, `server/routes/account-connections.mjs`,
`scripts/oauth-client.mjs`, `PRIVACY.md` (owner approval), `tests/academy-mcp-auth-provider.test.mjs`.

- `ACADEMY_PRACTICE_SCOPES` latch. With it off, every output equals the pinned baseline.
- Provider `scopes` = baseline + `academy:practice.read` (+ `.write` once PR 6 exists); advertised
  metadata, default scopes and the 401 challenge stay baseline.
- Before-hook: a practice scope is refused unless the signed-in user and the client id are the
  pilot pair; for the pair, the hook adds read (later write) to a request that lacks it **before the
  provider signs** (the fallback for hosts without step-up).
- Union challenge on a tool refusal; effective scopes = token scopes intersected with consent.
- Consent labels and per-scope copy that say what the grant allows, including that text sent to the
  host stays with it. `PRIVACY.md` currently says a connected app cannot read questions or answers.
- Operator command `revoke-scope`: revokes every grant carrying a practice scope (needed before any
  rollback below this release).

Tests: T15, T16, T17 of the A4 proposal; a non-pilot user or client gets no practice scope on any
path (authorize, continuation, code, refresh); a step-up never narrows an existing consent; the
Allow button works for the new labels; each control shown to fail when reverted.

### PR 3: read adapter and view

New: `server/academy/session/mcp-tools.mjs`, `session-widget.{html,mjs}` (view bytes unchanged,
SHA-256 `a3163b83…f484c` pinned; the harness reads the same file), `pilot-config.mjs` (flags, ids,
deadlines; exact `on`; unreadable means off), `content-gate.mjs` (list, disclosure digest).
Changed: `mcp-me.mjs` (a builder for eligible requests and one for the rest, chosen after the bearer
check; two modern handlers), `app.mjs` (the personal mount comes before the session service is
built at `:212`: pass a lazy getter), `session-app-production-unchanged.test.mjs`.

- Tools `academy_get_session` (model and app) and `academy_session_results` (app-only); channel
  `mcp` on both; practice only; trimmed results; `content` is a short summary; no source excerpt.
- Wire contract of [design.md](design.md): empty-card envelope, `content_not_permitted`.
- Eligibility = flag, user, exact client id, deadline; per-learner limit 60/min; pilot-only timing
  line.
- Flags `ACADEMY_MCP_SESSION_READ`, `ACADEMY_MCP_PRACTICE_APP`.

Tests: T18 to T20 and T22; not eligible means `tools/list`, `resources/list` and results
byte-identical in both protocol eras; a mock id is refused and a read never finalizes; no bank text
in `content`, `_meta` or errors; no excerpt; deadline passed with a live token; the AppBridge run
and the browser suites on the production-served view.

### PR 4: per-account web switch

Files: `server/app.mjs` (`/api/sign-in-options`, `:262-272`), client capability read unchanged.

- `webPracticeSessions: true` only for the signed-in pilot user, with `Cache-Control: no-store`; for
  everybody else the body stays byte-identical to today.
- Selection for the pilot user and course is filtered by PR 1's hook on web starts too, so sessions
  are compatible both ways.

Tests: flag-off identity; a second user and a signed-out request see no change; account switch in
one browser; the A6 L1 suites for the pilot account.

### PR 7: content list

`content/mcp-pilot-allowlist.yaml` (course, question ids, disclosure digests); CODEOWNERS approval
is the owner's written permission in git. Selection criteria for the owner to confirm: published,
evidence checks passing, spread over the domains of the course, no pending drift, ~30. Test: every id
eligible with a matching digest; an edited explanation or source link is refused.

### PR 5: latency bench

Extends `tests/session-app/mcp-submit-bench.mjs`: the real bearer verifier on a 4-connection auth
pool, the consent lock and token re-check, the receipt. Reports the parts separately
([acceptance.md](acceptance.md)). Still local, never a production number.

### Release and Phase R

Release PRs 1 to 5 and 7 with every new flag off; verify `/mcp` and `/mcp/me` transcripts, smoke,
and the runbook checks. Then the read-phase steps of [rollout.md](rollout.md), each its own owner
approval, and the Phase R checklist in ChatGPT. Stop on any `FAIL` of R3 or R4.

### PR 6: write tools (after Phase R and the written D2-P)

- `academy_start_session`, `academy_submit_answer`, `academy_finish_session`, app-only, schemas of
  the harness with `mode` practice; `answerable` set only when the write flag, scope and deadline
  hold.
- Receipt (HMAC, 15 minutes, bound to user, client, session, version, position, revision); order:
  authorization, gate, exact replay, receipt, write; `stale_item` recovery with a fresh receipt.
- Write guard: consent lock plus re-read of the presented token row, in the write transaction.
- Write step-up from `get` (union of read and write) and the fallback in the authorize hook for
  write; write deadline; flag `ACADEMY_MCP_SESSION_WRITE`.

Tests: the PR 6 list in [tasks.md](tasks.md), and the full flow through the pinned view with the
official AppBridge in both protocol eras.

### Phase W and end of pilot

[acceptance.md](acceptance.md) steps 1 to 12 in ChatGPT, then the same for Claude. Latency table
with at least 100 host samples. End of window: flags off, list emptied, app disconnected, results
written on #708 and #747. Switch writes off at once on any stop condition in the threat model.

### Open points the plan cannot close

- Whether either host steps up scopes, shows a per-call approval, hides app-only tools or keeps
  `_meta` from the model: only Phase R answers, and a `FAIL` changes the plan, not the evidence.
- Whether a second host (Claude) needs its own D2-P and D3-P terms: yes, a new client id and term.
- Retention of text by the hosts is outside Academy's erasure.

## Candidate questions

Proposal only: ids, no question text. The owner approves the final list by approving PR 7
(CODEOWNERS covers `content/`), which is also the written permission of D3-P.

Criteria, accepted 2026-12-09: course `agentic-ai-builder`; `status: published`; `reviewed` present;
every cited source `status: current`; no cited source among the five moved in the 2026-W50 drift
batch C; spread by domain weight (6, 10, 6, 8 of the course's mock quotas); within a domain, the
first n by SHA-256 of the id, so the choice is neither mine nor by topic.

Pool read from `content/` at `9259ca5`: 90 questions (19, 22, 23, 26 by domain). This reads the YAML
only. The bundle build and lint were not run (no Node toolchain in the lab session), and the pending
quarantine of 2026-12-05 may change what is eligible, so PR 7 re-checks every id against the built
eligible bundle and CI, and computes the disclosure digest.

| Domain | Questions |
| --- | --- |
| domain-1 (6) | q-8b2e5f1a9c34, q-a83c5e2f9b17, q-pf02c0d1e2f3, q-pf07b5c6d7e8, q-pf11f0a1b2c3, q-pf12a1b2c3d4 |
| domain-2 (10) | q-5e8a2c91f06d, q-7b2d9f4a1c63, q-b7d2a9f3e861, q-c71b4f9a3d85, q-c9e5a2f8d164, q-cc01a1b2c3d4, q-cc02b2c3d4e5, q-fc04a8b9c0d1, q-fi01c7d8e9f0, q-so02e6f7a8b9 |
| domain-3 (6) | q-3f7e821d6b04, q-df04b6c7d8e9, q-dl01a3b4c5d6, q-f3a8d1c6e924, q-fj01a9b0c1d2, q-la02d2e3f4a5 |
| domain-4 (8) | q-b4de81f9a062, q-cs02a5b6c7d8, q-de02b2c3d4e5, q-el02b1c2d3e4, q-rl01d7e8f9a0, q-rl04b6c7d8e9, q-ta01d2e3f4a5, q-ta03b4c5d6e7 |
