# Usage pricing catalog

`claude-firstparty.json` is the versioned rate card mounted into mctl-api at
`/etc/mctl-api/usage-pricing/catalog.json` via the `mctl-api-usage-pricing`
ConfigMap (`../../templates/mctl-platform/mctl-api-usage-pricing.yaml`), read
by `internal/usage/pricing.go` (mctlhq/mctl-api) at startup
(`USAGE_PRICING_CATALOG`). It is the single source of truth for the file — the
ConfigMap template embeds it with `.Files.Get`, never a second copy.

Every figure below is US dollars per million tokens (`web_search_per_call` is
USD per call), read from
https://platform.claude.com/docs/en/about-claude/pricing, retrieved
2026-09-26.

| canonical_model | input | output | cache_write (5m) | cache_read | web_search_per_call | source |
| --- | --- | --- | --- | --- | --- | --- |
| `claude-opus-5` | 5.00 | 25.00 | 6.25 | 0.50 | 0.01 | "Model pricing" table (base input / 5m cache writes / cache hits and refreshes / output tokens) |
| `claude-opus-5-5` | 4.00 | 20.00 | 5.00 | 0.20 | 0.01 | "Model pricing" table, retrieved 2026-09-30 |
| `claude-sonnet-5` | 2.00 | 10.00 | 2.50 | 0.20 | 0.01 | "Model pricing" table |
| `claude-sonnet-5-5` | 2.00 | 10.00 | 2.50 | 0.20 | 0.01 | "Model pricing" table, retrieved 2026-09-30 |
| `claude-haiku-4-5` | 1.00 | 5.00 | 1.25 | 0.10 | 0.01 | "Model pricing" table |
| `claude-haiku-5-5` | 0.10 | 0.50 | 0.125 | 0.01 | 0.01 | "Model pricing" table, prompts up to 100,000 tokens, retrieved 2026-10-17 |
| `claude-opus-5-6` | 4.00 | 20.00 | 5.00 | 0.20 | 0.01 | "Model pricing" table, retrieved 2026-12-22 |
| `claude-sonnet-5-6` | 2.00 | 10.00 | 2.50 | 0.10 | 0.01 | "Model pricing" table, retrieved 2026-12-22 |

`claude-opus-5-5` and `claude-sonnet-5-5` are their own entries (version
`2026-09-30-firstparty-1`, `effective_from: 2026-09-30T00:00:00Z`), added
when the agents moved from Opus 5 / Sonnet 5 to the 5.5 models. The catalog
is keyed by `canonical_model`, so without them every 5.5 row would be stored
unpriced. Sonnet 5.5's rates equal Sonnet 5's; Opus 5.5 is cheaper than
Opus 5 and its cache hits are 0.05x base input (\$0.20), not the usual 0.1x
(pricing page footnote 2). The `claude-opus-5` and `claude-sonnet-5`
entries stay for the rows recorded before the move.

`claude-opus-5-6` and `claude-sonnet-5-6` (version `2026-12-21-firstparty-1`,
`effective_from: 2026-12-21T00:00:00Z`, the day both models launched) are
priced like their 5.5 predecessors on input, output and cache writes. Cache
hits are 0.05x base input for both (pricing page footnote 2): \$0.20 for Opus
5.6 and \$0.10 for Sonnet 5.6. The Sonnet 5.5 row above carries 0.20, which
is the 0.1x multiplier; the page now lists 0.05x ($0.10) for Sonnet 5.5, so
that row may over-price cache reads. It is left as recorded (append-only
rule below) and tracked separately.

`web_search_per_call: 0.01` for all eight comes from the same page's
"Specific tool pricing -> Web search tool" section: $10 per 1,000 searches,
i.e. $0.01 per call.

## `claude-haiku-5-5`: flat card for a tiered price (known under-pricing)

`claude-haiku-5-5` (version `2026-10-17-firstparty-1`) was added when the
mctl-agents `cheap` profile moved to Haiku 5.5 (mctlhq/mctl-agents#663);
`claude-remote` already ran on it, unpriced until now. Haiku 5.5 is priced
**per request by prompt length**: up to 100,000 prompt tokens it costs the
rates in the table above, over 100,000 tokens (cache reads and writes
included) every dimension costs 5x: 0.50 input, 2.50 output, 0.625 cache
write, 0.05 cache read.

This card is flat because `internal/usage/pricing.go` has one rate set per
entry, and a usage record aggregates a whole query, so the per-request
prompt length that picks the tier is not on the row. It uses the
up-to-100k rates, which fit the short mechanical prompts the `cheap` profile
is for. **Any request whose prompt was over 100k tokens is under-priced by up
to 5x**; a session with many MCP tools attached can reach that from its
first turn. Treat Haiku 5.5 costs from this card as a lower bound.
Tier-aware pricing is mctlhq/mctl-api#642; when it lands, a new entry
supersedes this one (append-only rule below) and this section goes.

## `effective_from` rationale

`effective_from: 2026-09-01T00:00:00Z` is not arbitrary: the pricing page's
footnote 3 records that Claude Sonnet 5's $2/$10 became the standard price on
2026-09-01 (the scheduled increase to $3/$15 did not occur), and the usage
ledger's first rows are from 2026-09-24, when `usageWriter.enabled` was
flipped on. Every pilot row therefore resolves to this one card.

## Cache-write assumption

The provider publishes two cache-write rates: 5-minute (1.25x input) and
1-hour (2x input). `usage.Record` has a single, undifferentiated
`CacheWriteTokens` counter, and nothing in mctl-agents sets a `cache_control`
TTL, so the Claude Agent SDK's default (5 minutes) applies. This card uses the
5-minute column. If a runner ever opts into a 1-hour cache, cache writes will
be under-priced by 1.6x until a new card accounts for it.

## Append-only rule (ADR-012 invariant 7)

A price change is a **new entry** with a later `effective_from` and a new
`version` — never an edit to an existing entry. `Catalog.Calculate` resolves a
record by the instant it was recorded and stores both the derived cost and the
`version` that produced it, so editing an existing entry in place would
silently change the meaning of every row already priced from it. `NewCatalog`
also rejects two entries that claim the same
(`canonical_model`, `provider`, `effective_from`) triple.

## Restart requirement

mctl-api reads this file once at startup (`LoadCatalogFile`) and the mctl-api
chart renders no ConfigMap checksum annotation, so editing this file's content
does not by itself restart the pod. Every commit that changes the catalog's
content must also bump `ROLLOUT_MARKER` in
`platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml` in the same
commit, or the running pod keeps pricing from the old card.
