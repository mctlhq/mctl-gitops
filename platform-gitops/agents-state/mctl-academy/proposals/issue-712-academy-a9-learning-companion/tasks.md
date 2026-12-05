# Tasks: issue-712-academy-a9-learning-companion

Nothing below is authorized. `status: proposed`; no implementer, deploy, flag,
scope or account action.

## Gate

- [ ] 0. Owner: decide A9-D1..D6; approve a fresh digest; confirm readiness.
  X1: the manifest requires A8, A3, A6. Either wait, or merge a
  `mctlhq/.github` manifest PR that lets the counts-only slice A9a depend on A3
  alone and leaves the rest of A9 behind A8.

## A9a (one mctl-academy PR, default off)

- [ ] 1. `studyPlan` in `shared/progress.mjs` and `.d.mts`. DoD: unit tests for
  order, ties, domain without published questions, all solved; first step equals
  `recommendDomain`.
- [ ] 2. Commit a flag-off wire fixture from the base revision before changing
  server code. DoD: byte comparison green on base.
- [ ] 3. Web Progress page list and links (depends on 1). DoD: existing tests
  unmodified and green; keyboard and 320 px covered.
- [ ] 4. Flag `ACADEMY_MCP_STUDY_PLAN`, plan in view-only `_meta`, new immutable
  dashboard view version within budget (depends on 1, 2). DoD: `content` and
  `structuredContent` unchanged; key allowlist test; no question or objective id;
  earlier view URIs readable with unchanged bytes.
- [ ] 5. Parity, isolation, failed-read and mutation tests (depends on 3, 4).
  DoD: green in CI; reverting the empty-domain handling fails a test.
- [ ] 6. Docs: dashboard document and MCP guide facts. DoD: no readiness or
  certification claim; PRIVACY and consent files unchanged.

## Later, each separately approved

- [ ] 7. Release, deploy flag off, smoke; flag change; read-only host check.
- [ ] 8. Only with written permission or an approved licensed pilot set: amend
  A4/A8 for explanations through `academy_session_results`.

## Rollback

Flag off; no data change.
