# Stats dashboard: live token-sand chart of token share by model per day

## Context
The `mctl_stats_dashboard` MCP App has a "Models and spend" tab (`tab-usage`) that shows only all-time ledger aggregates. Issue #1372 asks for a WebGL card with one column per UTC day (14 days, today included), grains coloured by model, falling into place, with metric/scale/live/sound toggles. Data comes from `/api/v1/usage/summary` with `since`/`until`, one call per day, so the ledger API does not change. The card is admin-only like the rest of `usage`.

The view is embedded HTML (`internal/mcp/statsview/view.html`) that hosts cache by URI, so the URI is bumped to `view-5.html` and `view-4.html` is retired.

## User stories
- AS a platform admin I WANT a per-day chart of token share by model SO THAT I can see model mix shifts over two weeks.
- AS a platform admin I WANT a day whose read failed shown as unknown SO THAT a gap is never read as zero usage.
- AS a non-admin I WANT the dashboard unchanged and the ledger untouched SO THAT admin-only data does not leak.

## Acceptance criteria (EARS)
- WHEN an admin calls `mctl_stats_dashboard` THE SYSTEM SHALL return `usage.byDay` with exactly 14 entries, oldest first, the last being the current UTC day, each with `day` (YYYY-MM-DD), `missing` and `models`.
- WHEN building a day THE SYSTEM SHALL query `/api/v1/usage/summary` with `group_by=canonical_model`, `limit=1000`, `since` = day start UTC and `until` = next day start UTC.
- IF the ledger read for a day fails THEN THE SYSTEM SHALL set that day `missing=true`, leave `models` empty and add a message naming the day to `dataGaps`.
- IF the response for a day is `truncated` THEN THE SYSTEM SHALL treat the day as missing and add a `dataGaps` entry.
- WHILE the caller is not an admin THE SYSTEM SHALL return `byDay` as `[]` and SHALL NOT call the usage summary endpoint.
- THE SYSTEM SHALL bound the per-day queries by `statsTenantParallel` and the existing `statsCollectBudget`.
- WHEN the view has `byDay` data and WebGL is available THE SYSTEM SHALL render the sand card on the usage tab; IF WebGL is unavailable or `byDay` is empty THEN THE SYSTEM SHALL hide the card.
- WHEN the view renders THE SYSTEM SHALL give the five largest models their own colour, group the rest as "other", and mark missing days with "?".
- WHILE the card is on screen, the tab is visible, usage is available and the view is hosted THE SYSTEM SHALL re-request the tool every 60 s, unless the user turned live updates off; grains already in place SHALL NOT refall.
- THE SYSTEM SHALL serve `ui://mctl-stats/view-5.html`, keep `view-4.html` in `statsRetiredAppURIs` (answering resources/read, hidden from resources/list), and use the new URI in the tool description, metadata and the embedded snapshot.
- WHEN sound is enabled THE SYSTEM SHALL start audio only after a user click.

## Out of scope
- A `group_by=day` ledger dimension (fallback only if the 14 extra queries prove too heavy).
- Changes to `/api/v1/usage/summary` or the usage store.
- Sound tuning, real MCP Apps host validation beyond what the issue states.

## Open questions
- Is 14 extra aggregate queries per call plus a 60 s refresh acceptable? Proposal assumes yes; `group_by=day` is the documented fallback.
- The view strings are Russian, matching the existing view; assumed to stay Russian (the issue's text is).
