# Tasks: issue-714-academy-a11-distribution-metrics

Nothing below is authorized. `status: proposed`. No submission, registration,
analytics change or spend.

## Gate

- [ ] 0. Owner: A11-D1..D9; fresh digest; readiness.
  X1: the manifest requires A8, A2, A3 and #683. Either wait, or merge a
  `mctlhq/.github` manifest PR that lets tasks 1-4 depend on A2, A3 and #683
  only; A8-dependent rows stay `not_run`.

## Slice 1 (mctl-academy, no new collection)

- [ ] 1. Capability record and guide rendering from it. DoD: drift test red when
  a docs row and the record differ; unobserved capability renders as unverified;
  a row past the staleness age renders as not rechecked, computed at render time
  with an injected clock and tested on both sides of the boundary in noscript
  and client; every published "verified" status either has its stage criteria
  recorded or follows A11-D9; noscript and route tests green.
- [ ] 1a. Separate owner GO, because it acts on production with a synthetic
  learner: run and record the verified criteria of the anonymous and personal
  stages (task 1 ships either after this or with statuses handled per A11-D9).
  DoD: each criterion has result, date and release, or is recorded as not met;
  no activation baseline is required.
- [ ] 2. `/llms.txt`, if A11-D6 (a) (depends on 1). DoD: generated from the
  catalog; test rejects bank content and certification names.
- [ ] 3. Privacy and support pages per A11-D2. DoD: privacy text matches
  `PRIVACY.md` by test; owner approves any new wording.
- [ ] 4. Test that server, web client and MCP views need no model call. DoD:
  adding a fixture inference dependency to either manifest, a server outbound
  call, a cross-origin client fetch, a `connect-src` entry or a view
  `ui/message` fails it.
- [ ] 5. Metrics document with Tier A queries, the readiness table and the gate
  checklist. DoD: every metric has source, limits and "unknown" handling,
  including the Traefik mean and volume (unknown if the series is missing) and
  cross-host resume as unavailable; every gate item recorded or marked not met;
  no values containing personal data; sources dated.

## Later, each separately approved

- [ ] 6. Tier B per A11-D4: periodic in-process aggregate behind a default-off
  flag, PRIVACY.md sentence, then a mctl-gitops Promtail stage and panels. DoD:
  key and value allowlist test; no identifier and no per-request line; zero
  interval written; `max_idle_duration` longer than the interval; coverage rule
  red for a pod without a recent line and quiet when all report; 200 ms bucket
  boundary test; missing series shown as unknown.
- [ ] 7. After the A4 tables: session completion with a column grant that
  excludes `user_id`.
- [ ] 8. Only after D2 changes and an MCP answer write is built and enabled:
  design a cross-channel count. Until then shown as unavailable.
- [ ] 9. Directory or registry step for one named channel, after rechecking its
  rules.

## Rollback

Revert the PR; flag off for task 6.
