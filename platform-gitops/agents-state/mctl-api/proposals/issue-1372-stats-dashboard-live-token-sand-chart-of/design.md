# Design: issue-1372-stats-dashboard-live-token-sand-chart-of

## Current state
- `internal/mcp/stats.go`: `statsAppURI = "ui://mctl-stats/view-4.html"`; `statsRetiredAppURIs` holds `view.html`, `view-2.html`, `view-3.html`. `statsTenantParallel = 4`, `statsCollectBudget = 20s`.
- `collect` (around line 263) calls `fetchUsage` only when `id.admin()`; non-admins keep `emptyUsage()`.
- `fetchUsage` (line 783) runs six parallel `group_by` reads of `/api/v1/usage/summary?limit=1000` via `s.getJSON`, returns gaps as strings, and returns early with `Available=false` if all six fail.
- `statsUsage` (line 1804) has no time dimension; `usageRows` (line 858) turns `apiBucket` into `statsUsageRow{Key,Count,Cost,Input,Output,CacheRead,CacheWrite}`; `apiUsageSummary` carries `Truncated`.
- Time bound semantics: `internal/api/handlers_usage.go:260` parses `until`; `internal/usage/store.go:427-428` applies `recorded_at < until`. `until` is exclusive, so a record at midnight lands in exactly one day and the issue's concern is resolved; `since` handling should be confirmed as inclusive (`>=`) in the same function.
- The view is `internal/mcp/statsview/view.html`, embedded via `//go:embed`; tests in `internal/mcp/stats_test.go` reference `statsAppURI` and `statsRetiredAppURIs`.

Deployed state checked: none. This change is confined to the mctl-api source tree and embedded HTML; no tenant, hostname or env var is asserted. No mctl tool or gitops path was read, so nothing about the deployed replica count or ledger size is claimed (see Open questions).

## Proposed solution
1. `stats.go`: add `statsUsageDays = 14`, type `statsUsageDay`, field `ByDay []statsUsageDay \`json:"byDay"\`` on `statsUsage`, and `ByDay: []statsUsageDay{}` in `emptyUsage()`.
2. Add `fetchUsageDays(ctx, now)` as in the issue sketch (per-day goroutines, semaphore of `statsTenantParallel`, `Missing` on error or `Truncated`, gap messages, `slices.DeleteFunc` for empty gaps). Take `now` as a parameter (or a server clock) so tests are deterministic. Compile-check the sketch: it is uncompiled; the semaphore and index capture are fine, `since.Format(time.RFC3339)` gives UTC `Z`.
3. Call it from `fetchUsage`, run concurrently with the six group reads (same WaitGroup), append gaps, and set `u.ByDay` even on partial failure. If the six group reads all fail the early return still keeps `ByDay` so the card can show per-day data; `Available` semantics stay as today (card requires `Available` for refresh only).
4. Bump `statsAppURI` to `view-5.html`, append `view-4.html` to `statsRetiredAppURIs`, update the tool description string, and the URI in the view (snapshot meta and header).
5. `view.html`: apply the issue's diff (CSS `.sand-btn`, card markup, `sand` IIFE, `renderSand()` call in the main render). Review points for the implementer: the comment "Counts of a history that was not read..." is displaced by the inserted block and must stay attached to `recentRunsText`; the refresh clicks `btn-bridge-refresh` (verify it exists); `setInterval` must not fire when `document.hidden`; audio starts only inside the click handler; `shown` resets when sound toggled to replay.
6. Cost control: 14 queries per call, at most 4 in flight. Because the card self-refreshes every 60 s, each refresh costs 20 aggregate reads. Keep `statsCollectBudget` as the ceiling. If measured load is a problem, add a `group_by=day` dimension to `internal/usage/store.go` and replace the fan-out with one call (separate proposal).

## Alternatives
- `group_by=day` in the ledger: one query, but changes the API and store; deferred as the issue says.
- Server-side cache of per-day results for past days (past days are immutable except late writes): reduces load but adds staleness and state; not needed first.
- Client-side per-day calls from the view: rejected; the view makes no network requests by design.

## Platform impact
- No migrations; additive JSON field, older views ignore `byDay`. Hosts holding `view-4.html` still get the new HTML via the retired-URI path.
- Load: +14 ledger queries per admin dashboard call, +20 per minute-refresh while the card is visible; admin-only, bounded by parallelism 4.
- Risk: partial day data would skew shares; mitigated by treating truncated/failed days as `missing`. Risk: the 20 s collect budget could be exceeded under slow ledger; failures surface as missing days with gaps.
- WebGL/audio unverified in a real MCP Apps host; the card hides without WebGL.
