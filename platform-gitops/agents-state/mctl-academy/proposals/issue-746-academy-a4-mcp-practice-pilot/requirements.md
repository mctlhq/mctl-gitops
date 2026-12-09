# Academy a4-mcp: personal Practice MCP App pilot

## Context

mctlhq/mctl-academy#746 (epic #634, work item `a4-mcp`) asks for the session tools over MCP.
A4 D2 (no scored writes over MCP) and A4 D3 (no bank text to AI hosts without written permission)
rule out the full scope, so this is a narrow pilot, decided in principle on 2026-12-09: **the owner's own account, one host at a time (ChatGPT, then Claude), practice only,
one 30-day window, 30 listed questions of `agentic-ai-builder`**, in the existing session view.

Evidence is pinned to mctl-academy `9259ca5` (release 0.1.147). "A4" is the issue-707 proposal,
amended only in `design.md`. Nothing is authorized before Gate 0 (`tasks.md`).

## Owner decisions this proposal implements

| Id | Decision | Source |
| --- | --- | --- |
| O1 | A4 D2, option B: pilot exception D2-P (`design.md`) | [#746 comment 7549931772](https://github.com/mctlhq/mctl-academy/issues/746#issuecomment-7549931772) |
| O2 | A4 D3, option b: permission D3-P (`design.md`) | same |
| O3 | Web resume through a per-account switch | same |
| O4 | Create `academy:practice.read` and `academy:practice.write`; amend A4 D5; the consent-request fallback is allowed for the pilot pair | same |
| O5 | Publish as the #746 proposal; add `a4-mcp` to `a5.dependsOn` | same |
| T | Deploy access (Vault values, gitops values, merge to mctl-academy `main`) is the trusted boundary; the server enforces the limits from deploy-time values and fails closed; defence against a deploy-access holder is out of scope | Owner, 2026-12-09; recorded by the GO comment |
| W | One 30-day window covers both hosts in sequence, ChatGPT first | same |

O1-O5 are decisions in principle; none is in force before Gate 0. D2 and D3 stay in force for
every other account, host, client, course and mode.

## Requirements (EARS)

Eligibility
- R1. THE SYSTEM SHALL take the learner id only from the verified token row of `/mcp/me`; no tool
  input SHALL carry a user field.
- R2. THE SYSTEM SHALL treat a request as eligible only WHEN the token's user id equals
  `ACADEMY_MCP_PILOT_USER`, the token's client id equals `ACADEMY_MCP_PILOT_CLIENT`, that client's
  origin is the host allowed at this instant, and the read phase is in effect, which includes the
  instant being inside the window (`design.md`, "Deploy-time values"). This is the **pilot pair**
  check.
- R3. IF a request is not eligible THEN THE SYSTEM SHALL answer `tools/list`, `resources/list`,
  `resources/read` and every tool call on `/mcp/me` byte for byte as the same build does with
  every pilot value unset (the baseline).
- R4. THE SYSTEM SHALL admit exactly one client id at a time; the Claude client only from the
  switch date C.

Window
- R5. THE SYSTEM SHALL compute, on every request from the clock, one window from the activation
  date D: from D 00:00:00.000 UTC inclusive to D+30 00:00:00.000 UTC exclusive, covering both
  hosts. The last instant inside is D+29 23:59:59.999 UTC.
- R6. THE SYSTEM SHALL allow writes only from the write date W 00:00 UTC inclusive to the window
  end exclusive, with D <= W < D+30.
- R7. IF a pilot value is missing, malformed or out of range THEN THE SYSTEM SHALL fail closed to
  the "Missing" or "Malformed" column of the table in `design.md`, and the boot log SHALL name the
  variable (never its value) and its state (`unset` or `invalid`).

Tools and modes
- R8. WHILE the read phase is effective THE SYSTEM SHALL list, for eligible requests only,
  `academy_get_session` (model and app visible), `academy_session_results` (app only) and the
  session view resource.
- R9. WHILE the write phase is effective THE SYSTEM SHALL also list `academy_start_session`,
  `academy_submit_answer` and `academy_finish_session`, app only; otherwise it SHALL list none of
  them and refuse a direct call as an unknown tool.
- R10. IF a tool reaches a session by id or by resume whose mode is not `practice` THEN THE SYSTEM
  SHALL answer `mode_not_available`, with no snapshot, and write nothing; a `mode: mock_exam`
  argument is a schema error. Mock is never served.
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
  MCP, and `client_id` null on the web; neither app-only visibility nor the view receipt SHALL be
  described as proof that a human chose the answer.

Content
- R22. THE SYSTEM SHALL send bank text over MCP only for a question that is in
  `content/mcp-pilot-allowlist.yaml`, in the server's question bank, and whose disclosure digest
  in the list equals the digest of its current fields.
- R23. IF any item of a session fails R22 THEN THE SYSTEM SHALL answer `content_not_permitted`
  with no snapshot and no bank text, and a write SHALL change nothing.
- R24. THE SYSTEM SHALL send no source excerpt over MCP, and no correct option or explanation
  before the item is answered.
- R25. WHEN the pilot user starts a practice session of the pilot course over MCP THE SYSTEM SHALL
  draw only items that pass R22.
- R26. IF the list file is missing, unparsable, names another course, has a duplicate id, no entries
  or more than 30 entries THEN THE SYSTEM SHALL serve no bank text over MCP (fail closed).

Web resume
- R27. WHERE `ACADEMY_WEB_PRACTICE_SESSIONS_USERS` lists the signed-in user THE SYSTEM SHALL report
  `webPracticeSessions: true` from `/api/sign-in-options` to that user only, with
  `Cache-Control: no-store`, and only while the session service is mounted; every other answer
  SHALL equal the baseline, a malformed value lists no one, the session is read only when the list
  is valid and non-empty, and a failed session read SHALL answer 503, never the baseline body.

Logs and limits
- R28. THE SYSTEM SHALL log no learner id, client id, tool argument, question, answer, receipt or
  token; the pilot timing line SHALL use fixed keys.
- R29. THE SYSTEM SHALL keep the existing `/mcp/me` limits and the `mcp` daily caps of A4 D7
  (20 sessions, 200 items).

Privacy and erasure
- R30. BEFORE the first practice grant THE SYSTEM SHALL ship consent copy and `PRIVACY.md` text
  saying that a practice grant lets the app read the listed questions, the learner's answers and
  feedback; that text sent to a host cannot be deleted by Academy; that pilot attempts cannot be
  removed selectively; and how long the origin data is kept.

## Out of scope

Mock over MCP (#711), any new view version, other accounts, clients, courses or hosts at the same
time, publication or listing (#824), the web confirmation flow of A4 D2, the real host pilot of
A5 (A5-D5), and any defence against a deploy-access holder (decision T). The #746 acceptance runs
under O1 and O2 only: it is not the A5-D5 pilot, does not satisfy the A5b gates and is not A5
external-acceptance evidence.
