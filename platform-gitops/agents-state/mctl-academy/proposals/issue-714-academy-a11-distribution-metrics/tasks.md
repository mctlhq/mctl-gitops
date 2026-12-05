# Tasks: issue-714-academy-a11-distribution-metrics

Nothing below is authorized. `status: proposed`. No submission, registration,
analytics change or spend.

## Gate

- [ ] 0. Owner: A11-D1..D7; fresh digest; readiness.
  X1: the manifest requires A8, A2, A3 and #683. Either wait, or merge a
  `mctlhq/.github` manifest PR that lets tasks 1-4 depend on A2, A3 and #683
  only; A8-dependent rows stay `not_run`.

## Slice 1 (mctl-academy, no new collection)

- [ ] 1. Capability record and guide rendering from it. DoD: drift test red when
  a docs row and the record differ; unobserved capability renders as unverified;
  noscript and route tests green.
- [ ] 2. `/llms.txt`, if A11-D6 (a) (depends on 1). DoD: generated from the
  catalog; test rejects bank content and certification names.
- [ ] 3. Privacy and support pages per A11-D2. DoD: privacy text matches
  `PRIVACY.md` by test; owner approves any new wording.
- [ ] 4. Test that server dependencies and request paths need no model call.
  DoD: adding a fixture inference dependency or outbound call fails it.
- [ ] 5. Metrics document with Tier A queries and the readiness record. DoD:
  every metric has source, limits and "unknown" handling; no values containing
  personal data; sources dated.

## Later, each separately approved

- [ ] 6. Tier B: allowlisted counter behind a default-off flag, PRIVACY.md
  sentence, then a mctl-gitops Promtail stage and panels. DoD: key and value
  allowlist test; no identifier; missing series shown as unknown.
- [ ] 7. After A4 or a4-mcp: session completion and cross-channel counts with a
  column grant that excludes `user_id`.
- [ ] 8. Directory or registry step for one named channel, after rechecking its
  rules.

## Rollback

Revert the PR; flag off for task 6.
