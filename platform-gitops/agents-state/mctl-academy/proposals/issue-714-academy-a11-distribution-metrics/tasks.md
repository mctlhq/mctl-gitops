# Tasks: issue-714-academy-a11-distribution-metrics

Nothing below is authorized. `status: proposed`. No submission, registration,
analytics change or spend.

## Gate

Owner decisions A11-D1..D9 and X1, 2026-12-05, recorded on #714
(`design.md`). They authorize no task below.

- [ ] 0. Merged manifest change for X1 (mctlhq/.github#461): the item bound to
  #714 covers tasks 1-5 and depends on A2, A3 and #683. Then owner approval of a
  fresh digest and a separate owner GO; A8-dependent rows stay `not_run`. Until
  the merge the earlier manifest (A8, A2, A3, #683) applies.

## Slice 1 (mctl-academy, no new collection)

- [ ] 1. Capability record and guide rendering from it. DoD: drift test red when
  a docs row and the record differ; unobserved capability renders as unverified;
  a row past the staleness age renders as not rechecked, computed at render time
  with an injected clock and tested on both sides of the boundary in noscript
  and client; every published "verified" statement, anonymous host rows
  included, either has its stage criteria recorded as met or is shown as
  unverified when this ships (verified rule in requirements; A11-D9 for
  personal statuses); noscript and route tests green.
- [ ] 1a. Separate owner GO, because it acts on production with a synthetic
  learner; the GO names the test OAuth client registration to be used (new or
  existing) and its cleanup: run and record the verified criteria of the
  anonymous and personal stages (task 1 ships either after this or with statuses
  handled per A11-D9). DoD: each criterion has result, date and release, or is
  recorded as not met; an alert counts as not firing only with its rule observed
  loaded and its series present, else unknown and not met; the client
  registration used is recorded; no activation baseline is required.
- [ ] 2. `/llms.txt` with public facts (A11-D6) (depends on 1). DoD: generated
  from the catalog; test rejects bank content and certification names.
- [ ] 3. Privacy and support pages (A11-D2). DoD: privacy text matches
  `PRIVACY.md` by test; owner approves any new wording; no terms page unless a
  chosen directory needs it and the owner approves its text.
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

Tasks 6-9 are the remainder of #714, tracked by the unbound manifest item
`a11-followups` behind the first slice and A8; closing #714 on tasks 1-5 does
not satisfy them.

- [ ] 6. Tier B, only after a later owner yes (A11-D4) and after deciding how to
  handle Promtail being end of life (Promtail as drafted, or Alloy): periodic
  in-process aggregate behind a default-off flag, PRIVACY.md sentence, then a
  mctl-gitops log pipeline stage and panels. DoD: key and value allowlist test;
  no identifier and no per-request line; zero interval written;
  `max_idle_duration` longer than the interval; coverage rule red for a pod
  without a recent line and quiet when all report; 200 ms bucket boundary test;
  missing series shown as unknown.
- [ ] 7. After the A4 tables: session completion with a column grant that
  excludes `user_id`.
- [ ] 8. Only after D2 changes and an MCP answer write is built and enabled:
  design a cross-channel count. Until then shown as unavailable.
- [ ] 9. Directory or registry step for one named channel, after rechecking its
  rules and after the vendor permission request has been decided and, if wanted,
  sent (A11-D7). Its own approval; for Claude, submission counts as publication.

## Rollback

Revert the PR; flag off for task 6.
