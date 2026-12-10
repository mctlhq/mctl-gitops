# Tasks: issue-712-academy-a9-learning-companion

Nothing below is authorized. `status: proposed`; no implementer, deploy, flag,
scope or account action.

## Gate

Owner decisions A9-D1..D7 and X1, 2026-12-05, recorded on #712
(`design.md`). They authorize no task below.

- [ ] 0. Merged manifest change for X1 (mctlhq/.github#461): A9a, the item bound
  to #712, depends on A3 only. Then owner approval of a fresh digest and a
  separate owner GO. Until the merge the earlier manifest (A8, A3, A6) applies.

## A9a (one mctl-academy PR, both surfaces default off)

- [ ] 1. `studyPlan` in `shared/progress.mjs` and `.d.mts`. DoD: unit tests for
  order, ties, domain without published questions, all solved with no `work`
  step; first step equals `recommendDomain` when it is not null.
- [ ] 2. Commit flag-off wire and route fixtures from the base revision before
  changing server code. DoD: byte comparison green on base.
- [ ] 3. Web Progress page list from a guarded server read in
  `progressStore`, the `studyPlan` field of `/api/sign-in-options` and flag
  `ACADEMY_STUDY_PLAN_WEB`, default off (A9-D7) (depends on 1, 2). DoD: tests
  for guest, unsent row, refused row, failed sync with good read, failed and malformed
  read including `{attempts:[{}]}`; account switch, sign-out during read and
  clear during read, each red without its guard; read after clear waits for
  `DELETE`; failed `DELETE` marked until a clear succeeds, within the same page
  session; flag off: body bytes unchanged, no plan
  read, no `api_response` line; unreadable options show nothing; existing tests
  unmodified and green; keyboard and 320 px covered.
- [ ] 4. Flag `ACADEMY_MCP_STUDY_PLAN`, plan in view-only `_meta`, new immutable
  dashboard view version within budget (depends on 1, 2). DoD: `content` and
  `structuredContent` unchanged; key allowlist test; no question or objective id;
  `_meta` at most 2 KiB for every course and a synthetic eight-domain course;
  earlier view URIs readable with unchanged bytes.
- [ ] 5. Parity, isolation, failed-read and mutation tests (depends on 3, 4).
  DoD: green in CI; reading the device log or reverting the empty-domain
  handling fails a test.
- [ ] 6. Latency measurement on synthetic data (depends on 4). DoD: recorded
  p95 flag off and on by the method fixed in `requirements.md`, at most 200 ms
  and at most 10 ms added; inconclusive or missed means no flag.
- [ ] 7. Docs: dashboard document and MCP guide facts, including the text-only
  link gap. DoD: no readiness or certification claim; PRIVACY and consent files
  unchanged.
- [ ] 8. Privacy review of the `_meta` keys, the web read and the
  `sign-in-options` field (depends on 3, 4). DoD: recorded on the PR with its
  head SHA; a gate for task 9.

## Later, each separately approved

Task 9 belongs to A9a (`a9`). Task 10 is the remainder of #712, tracked by the
unbound manifest item `a9-explanations` behind `a9`, A8 and A6; completing A9a
or closing #712 on it does not satisfy task 10.

- [ ] 9. Release with flags off, smoke; after tasks 6 and 8, one change per
  flag; read-only host check.
- [ ] 10. Only for items covered by written permission or an approved licensed
  pilot set, with fresh consent for further learner data: amend A4/A8 for
  explanations through `academy_session_results`. DoD: a test mixing permitted
  and unpermitted items shows no payload for the latter and none without the new
  consent.

## Rollback

Flag off; no data change.
