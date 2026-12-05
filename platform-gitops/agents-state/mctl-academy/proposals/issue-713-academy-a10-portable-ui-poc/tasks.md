# Tasks: issue-713-academy-a10-portable-ui-poc

Nothing below is authorized. `status: proposed`.

## Gate

- [ ] 0. Owner: A10-D1..D5; A8 complete or a merged manifest change; fresh
  digest. If A10-D1 (a) and no consumer is named: record DEFER on #713 and stop
  (owner action).

## PoC (one branch or PR, local and synthetic)

- [ ] 1. Commit thresholds, synthetic fixtures and expected numbers. DoD: they
  precede any measurement in history.
- [ ] 2. `toA2ui` projection. DoD: byte-deterministic; fixtures carry no bank
  content.
- [ ] 3. V1 validator and renderer (depends on 2). DoD: negative fixtures
  rejected with text fallback; disabling the validator turns them red.
- [ ] 4. V2 official renderer, if A10-D2 (a) (depends on 2). DoD: pinned
  versions in the spike lockfile; root manifest, lockfile and image unchanged.
- [ ] 5. Measure V0-V2 (depends on 3, 4): sizes, parity, reference host in both
  eras, keyboard, 320 px, CSP and network log, code size. DoD: every cell PASS,
  FAIL or `NOT_RUN`.
- [ ] 6. Report ADOPT or DEFER with reopen condition; feed findings to
  mctlhq/.github#393/#376 only with owner approval to comment.

## Rollback

Delete the branch or `spikes/a2ui/`. Nothing deployed.
