# Design: issue-1572-perf-test-make-internal-pa-tests-faster

## Current state

- CI runs `go test -race -timeout 20m ./...` in the `test` job
  (`.github/workflows/build.yml`). The comment there notes that `internal/pa`
  and `internal/db` crossed the old 10 min timeout on #1421 and #1432. The same
  job also runs the PA S1 gate (`go test -count=1 ./docs -run S1Manifest` with
  `PA_S1_GATE_CLOSING=1`) and the "postgres-backed tests must not skip" step
  (`./internal/db/ ./internal/oauth/`). This change touches neither.
- `internal/pa` has 380 `func Test*` across about 50 `_test.go` files. No test
  calls `t.Parallel()`; `grep -rl "t.Parallel()" internal/pa/*.go` finds
  nothing.
- **Fixture path.** `newStore(t)` in `internal/pa/webhook_test.go:55-66` opens
  `file:<t.Name()>?mode=memory&cache=shared` and calls `db.Migrate`. It backs
  the following harnesses:
  - `newConvoHarness` (`conversation_test.go:115`)
  - `newRunLoopHarness` (`runloop_test.go:193`), via `newRunLoopHarnessOn`.
    This one also builds a `localjwt` issuer, a revocation cache, a pool
    provider, a PA-job verifier, a sealer, a `NewRunLoop` and a second
    `newConvoHarnessOn` over the same store.
  - `streamingHarness` (`streaming_test.go:92`), which is a `newRunLoopHarness`
    plus a claimed job.

  The tests call `newStore` about 27 times, `newRunLoopHarness` about 98 times
  and `newConvoHarness` about 18 times. Most of these calls are inside
  table-driven subtests, so each case pays one store and one full Migrate. The
  slowest tests named in the issue are all of this shape:
  - `TestConversations_S1I2_S1I3`: 9 cases, one `newConvoHarness` each.
  - `TestServeDraft_StoppedRunSendsNothing`: one case per `stopCases` entry,
    two `streamingHarness` each.
  - `TestRunLoop_ClaimActionsHint`: one `newRunLoopHarness` per claim.
  - `TestStreaming_FlagOff`: 6 cases plus a base harness.
  - `TestPresence_CancelledRunSendsNoFurtherDraft`: 5 cases.
- **Existing fix, not used here.** `db.MigrateCached`
  (`internal/db/migrate_cached.go`) is documented as "Migrate for tests". It
  builds a template once per process (`sync.Once`) and replays the template's
  final DDL plus the rows Migrate wrote. Per its doc comment, a fresh Migrate
  "under -race is about 0.35 s" on its own benchmark. It falls back to plain
  `Migrate` for Postgres, for a non-empty database, and for calls with
  TTL-exempt ids. `TestMigrateCachedMatchesMigrate` compares the two results.
  Inside `internal/pa`, only `sqliteStore` (`dispatch_acceptance_test.go:73`)
  uses it; `newStore` does not.
- **Measured** (investigation sandbox: 8 vCPU, go1.26.11, `-race -count=1`, one
  run each, on a scratch copy outside the clone):

  | Test | `newStore` with `db.Migrate` | with `db.MigrateCached` |
  |---|---|---|
  | `TestConversations_S1I2_S1I3` total | 48.73 s | 13.71 s |
  | per subtest (2nd to 9th) | 4.97-5.91 s | 0.84-1.12 s |
  | first subtest (pays the template build) | 5.91 s | 6.17 s |

  The fix leaves about 0.9 s per subtest under `-race`. Its parts (template
  apply, harness construction, the request itself) are not split out yet; the
  profile in task 1 does that.
- **Wall-clock waits in tests.** The investigation found these:
  - `waitFor` (`typing_test.go:48`) polls every 1 ms with a 5 s deadline. It
    only costs time while the condition is false.
  - `settled` (`typing_test.go:60`) sleeps 50 ms.
  - Fixed sleeps that assert that nothing happens: `streaming_test.go:259` (50
    ms, in `TestStreaming_FlagOff`), 564 (60 ms), 601, 709, 726, 805 and 995
    (20-100 ms); `streaming_e2e_test.go:65,110`;
    `streaming_tools_e2e_test.go:46,103`; `outbox_probe_test.go:626`.
  - Ticker intervals that tests shorten by writing unexported fields before
    the loop reads them: `fastTyping` sets `l.typing.interval` to 5 ms, and
    `fastPresence` sets `l.typing.refresh = 0`.

  Together these sleeps are seconds, not minutes. They are second-order next
  to the fixture cost.
- **Package-level mutable state touched by tests.** Tests write
  `botAPITimeout` in `webhookinfo_test.go:133`. `RunLoopConfig.Getenv` is
  injected (`runloop.go:180-182`); `newStreamFlag(...).getenv` is used, not
  `os.Setenv`. `metrics.New()` is constructed per test
  (`dispatch_acceptance_test.go:410`, `webhookmonitor_test.go:156`), not
  global. Package `var`s in non-test files are mostly constants, error values
  and templates (`runloop.go`, `outbox.go`, `card.go`, ...). Task 4 rechecks
  each one before a test that reaches it is parallelised. `storeSeq`
  (`dispatch_acceptance_test.go:71`) is an `atomic.Int64` and is safe.
- **Deployed state checked:**
  - `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram` (and
    `mctl-telegram-preview`) exist. This proposal changes only `_test.go` files
    in `internal/pa`, so no deployed configuration is relevant or asserted. No
    mctl MCP tool was needed.

## Proposed solution

The work is four ordered steps in one PR. Each step is measured before the
next starts, so the PR can report which step bought what.

1. **Profile (no code change).** Run `go test -race -json -count=1
   ./internal/pa > before.json` on main. Extract the durations of top-level
   tests and subtests with a small `jq` pipeline, which is written in the PR
   body, not committed. Classify the 30 slowest tests as:
   - sleep/poll: a fixed `time.Sleep` or `waitFor` dominates;
   - real timer: a ticker interval or a `time.After` deadline dominates;
   - fixture setup: time is per `newStore` / harness;
   - compute.

   To confirm the fixture class, compare the time per subtest with the number
   of harnesses the test builds.
2. **Slim the fixture.** Change `newStore` (`internal/pa/webhook_test.go:62`)
   from `db.Migrate(ctx, conn)` to `db.MigrateCached(ctx, conn)`. This is a
   one-line change. Per-test isolation is unchanged: every test still gets its
   own in-memory database, named by `t.Name()` and closed in `t.Cleanup`. The
   schema and seed rows are identical, which `TestMigrateCachedMatchesMigrate`
   guarantees. Also switch the SQLite branch of `outbox_probe_test.go` and
   `conversation_race_test.go`, if they have one; their Postgres paths keep
   `db.Migrate`, as `MigrateCached` already does internally. Then measure the
   package again. This is expected to be the dominant win.
3. **Remove waiting where the assertion can stay identical.** For each test
   that the profile classes as sleep/poll or timer after step 2:
   - When a test waits for something to happen, use the existing recorder
     counts with `waitFor`, or a channel signalled by the recorder
     (`draftRecorder`, `typingRecorder`, `sendRecorder` in the test files), in
     place of a fixed sleep.
   - When a test checks that nothing happens, "no draft after cancellation"
     needs a bounded observation window. Where the refresher or typing loop
     exposes a tick (the `typing` tracker's loop), wait for N further ticks
     instead of a fixed duration, using a test-only tick counter or hook. This
     is the one place a production hook may be added. It must be
     behaviour-preserving: a nil-by-default `func()` called after each tick, or
     an injected ticker, reviewed as such. If no such hook can be added
     cleanly, keep the sleep and list it as kept on purpose.
   - `TestStreaming_FlagOff`'s 50 ms sleep after `AdmitToolCall` asserts that
     the typing recorder stays at zero. Only replace it if the tick-based wait
     above is available; the assertion stays the same.
4. **Add `t.Parallel()` selectively.** Parallel top-level tests resume only
   after every serial top-level test in the package has finished its body. So
   a serial test that writes a global such as `botAPITimeout` can never overlap
   a parallel one. This is the rule that makes the selective approach safe. A
   test qualifies when:
   - it builds its own store and harness (`newStore`, `newConvoHarness`,
     `newRunLoopHarness`, `streamingHarness`, `sqliteStore`);
   - it writes no package-level variable;
   - it calls no `t.Setenv`;
   - it does not depend on the shared `TEST_DATABASE_URL` schema. Postgres
     variants are left serial: each builds its own schema, but they share one
     server and the guard step counts them.

   Start with the table-driven tests that dominate after step 2, and add
   `t.Parallel()` inside their subtests too, after capturing the loop variable.
   Go 1.22+ semantics make that capture unnecessary, but keep the code
   explicit. Every addition goes into a list in the PR with its justification.
   Any test that touches `botAPITimeout`, the static AST guard tests
   (`egress_guard_test.go`, `output_guard_test.go`, `trigger_ast_test.go`,
   `phase2_inert_test.go`, which read the source tree), or a shared recorder
   stays serial.

   `MigrateCached` concurrency: the template is built under `sync.Once`, and
   each `apply` uses a private connection and ATTACHes the template
   read-only. If `-count=5` shows `SQLITE_LOCKED` or "database table is
   locked" from the concurrent ATTACH, serialise the apply in `newStore` with
   a package-level `sync.Mutex`, which is test code only. It is still about
   5x cheaper than Migrate.

**Verification**
- Run `go test -race -count=5 ./internal/pa` locally and in CI. CI runs the
  normal single-count job; `-count=5` runs locally, and the CI evidence comes
  from the PR's own `test` job runs plus one manual `-count=5` run, reported as
  such.
- Scratch commit, dropped before merge: two parallel tests write to one
  shared `*runLoopHarness` or an unsynchronised map. Show the `-race` failure
  log in the PR.
- Build the before/after table from `go test -json` output, for both local
  runs and CI logs. Every number in it is labelled measured.

## Alternatives

- **A package-level shared store (one database for all tests), reset between
  tests.** This is faster still, but it breaks per-test isolation, which the
  issue requires. It also makes `t.Parallel()` impossible, and reset logic
  that misses a table creates order-dependent failures. Dropped.
- **Parallelise everything first, leave fixtures alone.** On a 4-vCPU hosted
  runner with `-race`, parallelism is bounded by about 4x CPU. The
  CPU-bound `db.Migrate` (schema reparse per `ALTER TABLE`) would still cost
  about the same total CPU. It would also need a shared-state audit of all 380
  tests to get any benefit. The fixture fix is one line, has already been
  proven equivalent by `TestMigrateCachedMatchesMigrate`, and gave about 5.7x
  per store in the measurement. Parallelism is kept as a later, selective step.
- **Shard `internal/pa` across CI jobs (#1476 O1), or raise `-timeout`.** Both
  are excluded by the constraints (no workflow change), and the issue notes
  that sharding cannot beat a single-package floor.

## Platform impact

- **Migrations / backward compatibility:** none. Only `_test.go` files change,
  plus at most one behaviour-preserving, nil-by-default test hook in
  `internal/pa` production code if task 3 needs it.
- **Resource impact:** CI `test` job time drops. `t.Parallel()` raises peak
  memory in the package under `-race`, because several in-memory SQLite
  databases and harnesses are alive at once. This is bounded by `GOMAXPROCS`
  on the runner.
- **Risks and mitigations:**
  - Concurrent `MigrateCached.apply` has never been exercised. Mitigation:
    `-count=5` under `-race`, with the mutex fallback described above.
  - `MigrateCached` hides a schema difference. Mitigation: this is already
    guarded by `TestMigrateCachedMatchesMigrate` in `internal/db`, and Postgres
    paths still run the real Migrate. `db.Migrate` on SQLite is still exercised
    by the template build and by `internal/db`'s own tests.
  - Flakiness from parallelism or shorter waits. Mitigation: every replaced
    sleep keeps the same assertion, "nothing happens" windows stay bounded and
    never shrink to zero, any flake is reported in the PR, and the affected
    test is reverted to serial instead of retried.
  - `t.Name()`-based database names collide across `-count=N`. They do not:
    `t.Cleanup` closes the connection, so the shared-cache memory database is
    freed, and `MigrateCached` falls back to `Migrate` if it ever meets a
    non-empty database.
