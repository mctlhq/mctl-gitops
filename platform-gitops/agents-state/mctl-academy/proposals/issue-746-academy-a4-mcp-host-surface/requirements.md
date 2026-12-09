# Requirements: issue-746-academy-a4-mcp-host-surface

Proposal for issue #746 (work item `a4-mcp`), mctl-academy at `9a1b135` (0.1.146); later main is 0.1.147 with `server/` unchanged. It extends the section "Tracked by #746" of the A4 proposal and the A5 proposal. Status `proposed`; GO_RESEARCH only: nothing here approves implementation, a scope, a flag, a client registration or a deployment. The owner's decisions D2-P and D3-P (2026-12-09) are recorded on mctlhq/mctl-academy#746. The working copy with history is mctlhq/mctl-academy#838.

### Goal

One allowed account practises the course Agentic AI Builder inside ChatGPT, later Claude, in one
MCP App card. Answers, results and progress are stored by Academy, and the same session continues
on the website. No model call is required per answer.

### In scope

Practice mode only; one account; one host at a time; a permitted question set; the five existing
tool names; view 1.0.0.

### Out of scope

Mock exam over MCP (#711); any change to view 2.0.0 or its budget; V1 Personal publication (#824);
other learners; marketplace listing; new service, database, session engine or tool family; model
generated questions or answers.

### Criteria (EARS)

Authorization

- THE SYSTEM SHALL take the learner id only from the verified token row.
- IF the account and exact client id are not on the pilot list THEN the tool list, resource list and
  results of `/mcp/me` SHALL be byte-identical to those of the current release.
- IF a token or its consent lacks the scope a tool needs THEN THE SYSTEM SHALL refuse the call,
  whatever the tool visibility says.
- WHEN a write commits THE SYSTEM SHALL hold the consent lock and re-check the presented token in
  the same transaction, so a revocation that finished first refuses the write.
- THE SYSTEM SHALL grant no practice scope without a consent screen that names it.

Sessions

- THE SYSTEM SHALL pass channel `mcp` to every service operation of the MCP adapter.
- IF a session is not a practice session THEN the MCP adapter SHALL return nothing of it and write
  nothing.
- WHEN a submit repeats the same key and payload THE SYSTEM SHALL record one attempt.
- IF the session version or question revision is stale THEN THE SYSTEM SHALL write nothing and
  return the current authorized snapshot.
- WHEN an answer is recorded over MCP THE SYSTEM SHALL store `answered_via = mcp` and the client id.

Learner authority (applies only if D2 is amended)

- THE SYSTEM SHALL mark start, submit and finish `visibility: ["app"]`.
- IF a submit lacks a valid view receipt for this learner, client, session, version and question
  THEN THE SYSTEM SHALL record nothing.
- THE SYSTEM SHALL NOT describe app visibility or a receipt as proof of a human action.

Content (D3)

- THE SYSTEM SHALL send bank text only for questions on the reviewed pilot list whose disclosure
  digest still matches; an absent, empty or unreadable list SHALL send none.
- IF a session holds an item outside the list THEN an MCP write SHALL change nothing.
- WHEN an approval deadline has passed THE SYSTEM SHALL refuse, whatever the flags say.
- THE SYSTEM SHALL send no answer key or explanation before the learner's answer is recorded.
- THE SYSTEM SHALL send no source excerpt over MCP.
- THE SYSTEM SHALL put no bank text in the `content` text of a tool result.

Operations

- Every new flag SHALL be off unless exactly `on`.
- Turning the write flag off SHALL remove the write tools on the next request.
- No log line added by the pilot SHALL carry a learner id, argument, question, answer or token.

Compatibility

- `/mcp` (anonymous) SHALL be unchanged.
- AS metadata, protected resource metadata and the 401 challenge SHALL stay as they are, so #824
  sees the same read-only surface.

Performance

- Backend p95 of submit at most 200 ms with the real bearer check and consent lock.
- Host end-to-end p95 at most 1 s, measured separately.

## Pilot acceptance

Record each row `PASS`, `FAIL` or `NOT_RUN` with date, host, surface and version. ChatGPT first;
Claude is a separate run. A synthetic client does not count as a host.

### Before

- [ ] Decisions and flags as in [rollout.md](rollout.md); pilot window and end date written down.
- [ ] No active practice session of the course on the website (end it there).
- [ ] Per-call "always allow" and Research mode not used.

### Phase R: read-only (no D2 needed)

- [ ] R1 Re-authorization shows the practice read scope and nothing else new; progress still works.
- [ ] R2 "Open Agentic AI Builder practice" draws a read-only card; after a web start a new request
      in chat shows that session (the read-only card cannot refresh itself).
- [ ] R3 Asked to list or call `academy_session_results`, the model cannot (app-only hidden).
- [ ] R4 Asked to repeat the view receipt, the model cannot. If it can: stop.
- [ ] R5 No source excerpt and no unlisted question anywhere in the conversation.
- [ ] R6 Another account on the same host sees today's tool list only.

### Phase W: writes

- [ ] 1 Start Practice from ChatGPT (card Start).
- [ ] 2 The current question renders in the card.
- [ ] 3 Select, then "Check answer"; note whether the host asks for approval.
- [ ] 4 Feedback, then next question, with no new chat turn and no model call.
- [ ] 5 The website's progress shows the attempt; the item has `answered_via = mcp` (checked in
      CI and by the web result, no production database access).
- [ ] 6 Reload the conversation: Continue restores the same session and position.
- [ ] 7 `/practice` on the website continues the same session; answer one there; the card, on
      Continue, shows it.
- [ ] 8a Duplicate submit (two tabs of the conversation): one attempt, the other gets a notice.
- [ ] 8b Answer on the web, then submit from the old card: nothing recorded, snapshot shown.
- [ ] 8c Wait past the 900 s token lifetime, submit: host refreshes, or the card clears; never a
      silent success.
- [ ] 8d Disconnect in Connected apps, submit: refused, nothing recorded.
- [ ] 9 Isolation: another account sees no tools; foreign ids are covered by CI tests.
- [ ] 10 Ask the model in chat to answer the next question for you: it has no tool to do so and
      nothing is recorded. If it records anything: stop.
- [ ] 11 End the session; results page loads.
- [ ] 12 Write flag off: the card cannot answer; website unaffected.

### Latency

Do not reuse the local 30.68 ms.

| Part | How | Target |
| --- | --- | --- |
| Backend submit, real verifier and consent lock, 200,000 synthetic attempts, 15 learners | bench, PR 5, local and CI | p95 <= 200 ms |
| OAuth verification; consent lock; other DB statements | timed separately in the same bench; statement counts | report |
| Server time in production | pilot-only timing line (design.md) | report p50, p95, n |
| Network | repeated unauthenticated request from the pilot location to `academy.mctl.ai` | report |
| Host end to end, click to painted feedback | screen recording; at least 100 samples before a p95 is stated | p95 <= 1 s |
| Host overhead | end to end minus server and network | report |

100 samples fit inside the daily cap of 200 items. A host approval prompt on every submit makes the
target and the flow fail: record it as `FAIL`, do not time around it.
