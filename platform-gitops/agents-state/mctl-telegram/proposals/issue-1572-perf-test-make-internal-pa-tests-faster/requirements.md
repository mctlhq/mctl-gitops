# Make internal/pa tests faster under -race (#1476 O2, slice 1)

## Context

`internal/pa` is the longest package on the `test` critical path. Under
`go test -race -timeout 20m ./...` (`.github/workflows/build.yml`) it takes about
900 s at p50 and 951 s at p95. That is 75-81% of the 20 min per-package timeout,
and sharding cannot help, because one package cannot be split. The package is
fully serial: none of its 380 top-level tests calls `t.Parallel()`.

The investigation found a measured, dominant cause. The package's shared store
helper `newStore` (`internal/pa/webhook_test.go`) runs the full `db.Migrate` on
every fresh in-memory SQLite database. The repository already has
`db.MigrateCached` (`internal/db/migrate_cached.go`), a test-only replay of a
template migrated once per process. More than 60 other test files use it, and
`TestMigrateCachedMatchesMigrate` proves it gives the same result as
`db.Migrate`. `internal/pa` uses it only in `sqliteStore`
(`dispatch_acceptance_test.go`). The harnesses behind most slow tests
(`newConvoHarness`, `newRunLoopHarness`, `streamingHarness`) all go through
`newStore`. There are about 27 direct call sites and about 98
`newRunLoopHarness` call sites, many of them inside table-driven subtests.

Measured in the investigation sandbox (8 vCPU, `-race`, `-count=1`, one run):
`TestConversations_S1I2_S1I3` took 48.7 s with `db.Migrate` and 13.7 s with
`db.MigrateCached`. Per subtest that is about 5.2 s before and 0.9 s after; the
first subtest pays the one-time template build. This proposal makes that change
first, then removes wall-clock waits, then adds `t.Parallel()` only where it is
safe and justified. Each step is measured.

## User stories

- AS a contributor I WANT `internal/pa` tests to finish well inside the 20 min
  `-race` timeout SO THAT adding tests does not make CI time out.
- AS a reviewer I WANT before and after timings labelled as measured, and a
  justification for each parallelised test, SO THAT I can trust the speedup
  and know coverage is unchanged.
- AS a maintainer I WANT the tests to stay deterministic under `-race` SO THAT
  the speedup does not cost flaky CI runs.

## Acceptance criteria (EARS)

- WHEN `newStore` (`internal/pa/webhook_test.go`) creates a fresh SQLite store
  THE SYSTEM SHALL migrate it with `db.MigrateCached` instead of `db.Migrate`.
- WHEN a test needs a Postgres store or a database that already has a schema
  THE SYSTEM SHALL still get plain `db.Migrate`. `db.MigrateCached` falls back
  to it on its own, and the Postgres helpers `newPostgresStore` and
  `postgresStore` are not changed.
- WHEN the PR is opened THE SYSTEM SHALL include a profile from
  `go test -race -json -count=1 ./internal/pa`, run before any change. The 30
  slowest tests are each classified as sleep/poll, real timer, fixture setup or
  compute.
- WHEN a test waits on wall-clock time (`time.Sleep`, or a poll with no
  synchronisation point) and an existing hook or an injected clock can express
  the same condition THE SYSTEM SHALL use that hook or clock. The test asserts
  the same thing as before.
- IF a sleep exists to prove that something does not happen (for example
  `settled` in `typing_test.go`, or the 40-60 ms sleeps in `streaming_test.go`
  that check "no further draft") and no deterministic replacement asserts the
  same thing THEN THE SYSTEM SHALL keep the sleep, and the PR SHALL list it as
  kept on purpose.
- WHEN `t.Parallel()` is added to a test THE SYSTEM SHALL list that test in the
  PR with its shared-state justification. The test uses no global registries,
  no package-level variables it writes (for example `botAPITimeout`), no
  process env (`t.Setenv`, `os.Setenv`), no `time` overrides and no shared
  store.
- IF a test reads or writes package-level mutable state THEN THE SYSTEM SHALL
  leave it serial.
- WHILE the change is in review THE SYSTEM SHALL keep `-race` on, the
  `-timeout 20m`, the PA S1 gate step and the "postgres-backed tests must not
  skip" step exactly as they are in `.github/workflows/build.yml`.
- WHILE the change is in review THE SYSTEM SHALL delete, skip or weaken no test.
  Any assertion change SHALL be called out and justified in the PR body.
- WHEN the PR is marked ready THE SYSTEM SHALL have passed
  `go test -race -count=5 ./internal/pa`, both locally and in CI. Any flaky run
  SHALL be reported in the PR, not retried silently.
- WHEN the PR is opened THE SYSTEM SHALL include a before/after table labelled
  "measured": package wall time locally and from CI logs, and the 20 slowest
  tests.
- WHEN `t.Parallel()` tests are introduced THE SYSTEM SHALL show once that a
  parallel test made to share a fixture fails under `-race`. This is done in a
  scratch commit that is dropped before merge, and the PR links the failing run.

## Out of scope

- Any change to `.github/workflows/**`, required checks, rulesets, runners or
  the `-timeout` value.
- `cmd/server` and `internal/db`. These are follow-up slices.
- The `internal/pa/*` subpackages (`jobs`, `convo`, `linking`, ...). These are
  separate Go packages with their own timings.
- Production behaviour changes. The only permitted production change is a
  behaviour-preserving clock or hook injection that is needed to remove a
  wall-clock wait, and it is reviewed as such.
- Changes to `db.MigrateCached` itself, unless step 4 shows it is unsafe under
  concurrent use (see Open questions).

## Open questions

- Is it safe to run `db.MigrateCached.apply` at the same time from parallel
  tests? Each call ATTACHes the same shared-cache template
  (`file:mctl_migrate_template?mode=memory&cache=shared`) and reads from it.
  No package in the repository combines `MigrateCached` with `t.Parallel()`
  today, so this has never been exercised. The proposal assumes concurrent
  read-only ATTACH is safe and checks it with `-race -count=5`. If it produces
  `SQLITE_LOCKED` or flakes, the fallback is a package-level mutex around the
  apply in `newStore`. That is cheap, since the apply is about 0.9 s against
  about 5 s for a full Migrate.
- How large the speedup is in CI is not known until it is measured. The
  sandbox ratio of about 5.7x per store, and the hypothesis that fixture setup
  dominates most of the 380 tests, are verified only on
  `TestConversations_S1I2_S1I3`. The PR reports what the CI logs show.
- Whether `t.Parallel()` is worth adding once fixtures are cheap. If step 1
  already brings the package well under about 5 min, the parallel step may be
  limited to the few remaining long table tests, to keep the review surface
  small. This is decided from the step 1 measurement.
