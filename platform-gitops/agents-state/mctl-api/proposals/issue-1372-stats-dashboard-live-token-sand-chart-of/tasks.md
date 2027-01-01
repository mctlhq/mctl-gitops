# Tasks: issue-1372-stats-dashboard-live-token-sand-chart-of

- [ ] 1. Add `statsUsageDays`, `statsUsageDay`, `statsUsage.ByDay`, `emptyUsage` init in `internal/mcp/stats.go` — DoD: compiles, JSON shows `byDay: []` for empty usage.
- [ ] 2. Implement `fetchUsageDays(ctx, now)` and call it from `fetchUsage`, appending gaps (depends on 1) — DoD: 14 ordered days, failed/truncated days `missing` with a `dataGaps` entry, parallelism <= `statsTenantParallel`.
- [ ] 3. Confirm `since` is inclusive and `until` exclusive in `internal/usage/store.go` (around line 420) — DoD: finding recorded in a code comment or test.
- [ ] 4. Bump `statsAppURI` to `view-5.html`, add `view-4.html` to `statsRetiredAppURIs`, update tool description — DoD: existing URI tests in `stats_test.go` pass.
- [ ] 5. Apply the view diff to `internal/mcp/statsview/view.html`, keeping the displaced comment attached to `recentRunsText` (depends 1, 4) — DoD: view renders in a browser with snapshot, missing day and >5 models.
- [ ] 6. Run `go fmt`, `go vet`, `golangci-lint`, `go test -p 1 ./internal/mcp/...` — DoD: clean; tool count unchanged in `server_test.go`.

## Tests
- [ ] T1. Admin: `byDay` has 14 entries ending at today UTC, each query carries correct `since`/`until` and `group_by=canonical_model`.
- [ ] T2. One day's upstream read fails: that day `missing`, gap listed in `dataGaps`, other days intact.
- [ ] T3. Truncated response marks the day missing.
- [ ] T4. Non-admin: `byDay` is `[]` and the usage endpoint is never called.
- [ ] T5. Usage store: a record at exactly `until` is excluded and at `since` is included.
- [ ] T6. Browser test (`stats_browser_test.go` style) for the card hidden without `byDay`/WebGL.

## Rollback
Revert the PR: `byDay` is additive and the URI returns to `view-4.html`; remove `view-4.html` from the retired list in the same revert. No data migration.
