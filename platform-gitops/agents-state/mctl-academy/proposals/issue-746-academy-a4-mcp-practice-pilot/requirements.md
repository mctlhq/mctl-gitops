# Academy a4-mcp: personal Practice MCP App pilot

## Context

Issue mctlhq/mctl-academy#746 (epic #634, work item `a4-mcp`, split from #707) asks for the
session tools over MCP with least-privilege read and write scopes. Under A4 D2 (no scored writes
over MCP) and A4 D3 (no question-bank text to AI hosts without written permission) it cannot be
done in full. This proposal defines a narrow pilot that the owner decided in principle on
2026-12-09: **the owner's own account, one host at a time (ChatGPT, then Claude), practice only,
one 30-day window, 30 listed questions of `agentic-ai-builder`**, in the existing session view.

Evidence is pinned to mctl-academy `main` at `9259ca5` (release 0.1.147); file:line references
are to that commit. "A4" is the issue-707 proposal, whose files are not edited; its amendments are
stated in `design.md`, "Amendments to A4". The proposal stays `proposed` and authorizes nothing
until Gate 0 (`tasks.md`).

## Owner decisions this proposal implements

| Id | Decision | Source |
| --- | --- | --- |
| O1 | A4 D2, option B: pilot exception D2-P, on the conditions in its text (`design.md`). Waives the #634 confirmation gate for this pilot only | [#746 comment 7549931772](https://github.com/mctlhq/mctl-academy/issues/746#issuecomment-7549931772) |
| O2 | A4 D3, option b: permission D3-P for 30 listed questions, on the terms in its text (`design.md`); never source excerpts | same |
| O3 | Web resume through a per-account switch | same |
| O4 | Create `academy:practice.read` and `academy:practice.write`; amend A4 D5; the consent-request fallback is allowed for the pilot pair | same |
| O5 | Publish as the #746 proposal; add `a4-mcp` to `a5.dependsOn` | same |
| T | The trusted boundary is deploy access. Whoever can change Vault values, gitops values or merge to mctl-academy `main` is trusted, as everywhere on the platform. The limits are enforced by the server from deploy-time values and fail closed. Defending against a malicious or careless deploy-access holder is out of scope and written down as an accepted risk | Owner, 2026-12-09, in the authoring session; recorded on #746 by the GO comment |
| W | One 30-day window covers both hosts in sequence, ChatGPT first, then Claude; it is not 30 days per host | Owner, 2026-12-09, same session and record |

O1-O5 are decisions in principle; none is in force before Gate 0. D2 and D3 stay in force for
every other account, host, client, course and mode.

## Requirements (EARS)

Eligibility
- R1. THE SYSTEM SHALL take the learner id only from the verified token row of `/mcp/me`; no tool
  input SHALL carry a user field.
- R2. THE SYSTEM SHALL treat a request as eligible only WHEN the token's user id equals
  `ACADEMY_MCP_PILOT_USER`, the token's client id equals `ACADEMY_MCP_PILOT_CLIENT`, that client's
  origin is the host allowed at this instant (`design.md`, "Deploy-time values"), and the pilot is
  configured. This is the **pilot pair** check.
- R3. IF a request is not eligible THEN THE SYSTEM SHALL answer `tools/list`, `resources/list`,
  `resources/read` and every tool call on `/mcp/me` byte for byte as release 0.1.147 does.
- R4. THE SYSTEM SHALL admit exactly one client id at a time; a second host needs a changed
  deploy value, and the Claude client is admitted only from the switch date, never before
  ChatGPT's period.

Window
- R5. THE SYSTEM SHALL compute, on every request from the clock, one window from the activation
  date D: from D 00:00:00.000 UTC inclusive to D+30 00:00:00.000 UTC exclusive, covering both
  hosts. The last instant inside is D+29 23:59:59.999 UTC.
- R6. THE SYSTEM SHALL allow writes only from the write date W 00:00 UTC inclusive to the window
  end exclusive, with D <= W < D+30.
- R7. IF a required pilot value is missing, or any pilot value is malformed or out of range, THEN
  THE SYSTEM SHALL treat the pilot as off: no request is eligible, no practice scope is granted,
  and the boot log names the value and its state (`unset` or `invalid`, never merged). A missing
  write date only keeps writes off; a missing Claude switch date only keeps the host to ChatGPT.

Tools and modes
- R8. WHILE the read phase is effective THE SYSTEM SHALL list, for eligible requests only,
  `academy_get_session` (model and app visible), `academy_session_results` (app only) and the
  session view resource.
- R9. WHILE the write phase is effective THE SYSTEM SHALL also list `academy_start_session`,
  `academy_submit_answer` and `academy_finish_session`, app only; otherwise it SHALL list none of
  them and refuse a direct call as an unknown tool.
- R10. IF a tool names or resolves to a session whose mode is not `practice` THEN THE SYSTEM SHALL
  answer `mode_not_available`, with no snapshot, and write nothing. Mock is never served.
- R11. THE SYSTEM SHALL put no bank text in a result's `content`; `content` is one line from a
  fixed template per tool.

Scopes and consent
- R12. THE SYSTEM SHALL create `academy:practice.read` and `academy:practice.write` only behind
  the latch `ACADEMY_PRACTICE_SCOPES`; with the latch off the provider knows neither.
- R13. THE SYSTEM SHALL require `academy:progress.read` and `academy:practice.read` for the read
  tools and the view, plus `academy:practice.write` for the write tools; the effective scopes are
  the token's scopes intersected with the stored consent.
- R14. IF the signed-in user and the requesting client are not the pilot pair, or the matching
  phase is not effective, THEN THE SYSTEM SHALL refuse a practice scope at authorize, at consent
  continuation, at code issue and at refresh, also when an existing consent covers it.
- R15. THE SYSTEM SHALL grant no practice scope without a consent screen that names it with its
  own label and copy; no write is pre-granted.
- R16. WHILE `ACADEMY_MCP_PRACTICE_CONSENT_FALLBACK` is exactly `on` THE SYSTEM SHALL, for the
  pilot pair only, add `academy:practice.read` to the consent request during the read phase, and
  `academy:practice.write` only WHEN the stored consent already holds the read scope and the write
  phase is effective.
- R17. THE SYSTEM SHALL keep AS metadata, PRM, the 401 challenge and operator client rows at the
  baseline.

Every call
- R18. THE SYSTEM SHALL check eligibility, phase, effective scopes and the content gate on every
  tool call and every `resources/read`, never once per connection.
- R19. WHEN a write tool runs THE SYSTEM SHALL, inside the write transaction and before the first
  session row lock, take `academy_oauth_lock_consent` for the user, the client and the write
  tool's required scope set, and re-read the token row; IF either fails THEN it SHALL roll back
  and answer `invalid_token`.
- R20. WHEN a submit arrives without a valid, unexpired view receipt bound to user, client,
  session, version, position and question revision THE SYSTEM SHALL record nothing and answer
  `stale_item` with the current snapshot and a fresh receipt; an exact replay of a recorded submit
  SHALL return its recorded result.
- R21. THE SYSTEM SHALL store `answered_via = 'mcp'` and the client id on every item answered over
  MCP, and `client_id` null on the web.
- R22. THE SYSTEM SHALL NOT describe app-only visibility or the view receipt as proof that a human
  chose the answer.

Content
- R23. THE SYSTEM SHALL send bank text over MCP only for a question that is in
  `content/mcp-pilot-allowlist.yaml`, in the server's question bank, and whose disclosure digest
  in the list equals the digest of its current fields.
- R24. IF any item of a session fails R23 THEN THE SYSTEM SHALL answer `content_not_permitted`
  with no snapshot and no bank text, and a write SHALL change nothing.
- R25. THE SYSTEM SHALL send no source excerpt over MCP, and no correct option or explanation
  before the item is answered.
- R26. WHEN the pilot user starts a practice session of the pilot course over MCP THE SYSTEM SHALL
  draw only items that pass R23.
- R27. IF the list file is missing, unparsable, names another course, has a duplicate id, no entries
  or more than 30 entries THEN THE SYSTEM SHALL serve no bank text over MCP (fail closed).

Web resume
- R28. WHERE `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` lists the signed-in user THE SYSTEM SHALL report
  `webPracticeSessions: true` from `/api/sign-in-options` to that user only, with
  `Cache-Control: no-store`; every other answer SHALL be unchanged, and a malformed value lists no
  one.

Logs and limits
- R29. THE SYSTEM SHALL log no learner id, client id, tool argument, question, answer, receipt or
  token; the pilot timing line SHALL use fixed keys.
- R30. THE SYSTEM SHALL keep the existing `/mcp/me` limits and the `mcp` daily caps of A4 D7
  (20 sessions, 200 items).

Privacy and erasure
- R31. BEFORE the first practice grant THE SYSTEM SHALL ship consent copy and `PRIVACY.md` text
  saying that a practice grant lets the app read the listed questions, the learner's answers and
  feedback; that text sent to a host cannot be deleted by Academy; that pilot attempts cannot be
  removed selectively; and how long the origin data is kept.

## Out of scope

Mock over MCP (#711), any new view version, other accounts, clients, courses or hosts at the same
time, publication or listing (#824), the web confirmation flow of A4 D2, the real host pilot of
A5 (A5-D5), and any defence against a deploy-access holder (decision T).
