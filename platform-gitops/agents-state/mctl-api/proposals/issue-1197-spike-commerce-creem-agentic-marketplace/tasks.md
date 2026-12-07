# Tasks: issue-1197-spike-commerce-creem-agentic-marketplace

Stage A (tasks 1-5) is documentation only and is the scope this proposal asks to approve. Stage B (tasks 6-12) is the recorded design. It is executed only after a separate owner GO, with offline fixtures only: no vendor calls, signup, charging or deployment.

- [ ] 1. Write `docs/commerce/creem-agentic-marketplace-spike.md` with a pinned-sources table. Include the Creem agentic-marketplace doc URL with blob SHA `bf980dc9966197c911c90befdbb29c3ebf73626b`, the agentic payment terms, and the account-review, re-review and rejected-accounts guides. Each source gets an observed date and a "reverify at implementation" flag. — DoD: every external claim in the doc cites a row; no account, store or personal identifiers.
- [ ] 2. Add the eligibility/readiness matrix (depends on 1). — DoD: every gate (invitation, store review, risk review, Marketplace enabled, product category, fees, geography, payouts, #429 legal/KYC, #428 SKU) has a status, an evidence class (provider evidence / owner-private unverified / hypothesis) and an owner issue. No approval or rejection is claimed.
- [ ] 3. Add the contract mapping and the code reuse/gap section. — DoD: the doc cites `commerce.Store.GrantEntitlement`, `RetireEntitlement`, `holdEntitlementUnit` (fallback to budget when `activePackages == 0`), the `commerce_entitlements_invoice` (tenant_id, invoice_ref) index, `GrantCommerceEntitlement` (admin-only), `zitadelhook.VerifySignature`, `refreshstore` token hashing, `auth.AgentRunResolver` and `netsafe`. It records MCP Check / x402 as not present in this repo.
- [ ] 4. Add the order-to-grant-to-use-to-refund sequence, the MCP Check vs MCP Builder comparison, and economics with each metric measured or marked "unknown". — DoD: Builder gaps (job store, artifacts, GitHub delivery, refund after delivery, #450/#451 dependency) are listed; no pricing decision is made.
- [ ] 5. Add the negative-case test plan (the Tests section below) and the recommendation. — DoD: adapter REUSE_THIN_ADAPTER; next step AMEND (Stage B fixtures only after owner GO); Stage C DEFER until the external gates and #429/#428 clear. Blocking reasons are listed.
- [ ] 6. (Stage B, after owner GO) Add the additive schema to `internal/commerce/store.go`: `commerce_marketplace_operations`, `commerce_marketplace_orders` (global UNIQUE on provider, mode, order_ref, allocation), `commerce_marketplace_grants`, and `commerce_entitlements.fail_closed BOOLEAN NOT NULL DEFAULT false`. — DoD: the schema applies idempotently twice; existing tests are green.
- [ ] 7. (depends on 6) Make `holdEntitlementUnit` honor `fail_closed`, and add `ReverseEntitlement` and `RetireEntitlementsForGrant`. — DoD: a fail-closed capability with only retired or reversed packages returns `ErrEntitlementExhausted`; non-fail-closed behaviour is unchanged.
- [ ] 8. (depends on 6) Add `internal/commerce/creem`: raw-body HMAC verification with rotation and test/live secret sets, a strict payload schema, the allowlist and product mapping, and the operation state machine with first-answer-wins. — DoD: unit tests T1-T6 pass.
- [ ] 9. (depends on 7, 8) Issue `mkt_` keys (SHA-256 hash only) and add the `auth.MarketplaceKeyResolver`, routed by prefix and scoped to the check and diagnostic routes only. Keep encrypted replay material for at most 15 min. — DoD: T7-T9 pass; the key never reaches `/mcp` or the admin commerce routes.
- [ ] 10. (depends on 8, 9) Add `internal/api/handlers_creem_marketplace.go` and the routes in `router.go`, behind `CREEM_MARKETPLACE_ENABLED` (default off) and gated by `COMMERCE_DISABLED`. Add a pending worker and result reporter behind an interface, faked in tests. — DoD: route off by default; `go vet` and `golangci-lint` are clean.
- [ ] 11. (depends on 9) Add the diagnostic and check endpoints: `netsafe`-guarded, allowlisted, HTTPS, `initialize` and `tools/list` only, through `Reserve` / `Finalize`. — DoD: T10-T11 pass.
- [ ] 12. (depends on 10, 11) Write the offline signed fixture suite and a runbook section on kill switches, key disable, manual partial-refund reconciliation, and the boundary between local fixtures, vendor review and live proof. — DoD: the full test list passes against TEST_DATABASE_URL with `go test -p 1 ./...`.

## Tests

- [ ] T1. Invalid, missing, stale and future signatures are refused with no row written; rotated secrets are accepted.
- [ ] T2. Duplicate `operationId` with an identical payload returns the stored answer; a different payload returns idempotency-conflict.
- [ ] T3. `provision` and `checkout.completed` for the same order produce exactly one entitlement; the same order presented under two tenants is refused.
- [ ] T4. Cross-store, product, price, currency or action mismatches are refused; an unpaid order is refused.
- [ ] T5. A test-mode ask with a live secret (and vice versa) is refused; test asks never write live rows.
- [ ] T6. Reordered events: `top_up` before `provision` stays pending then refuses at its deadline; `revoke` before `provision` leaves a tombstone that blocks a later provision.
- [ ] T7. `top_up` adds units once and mints no second key; `revoke_credit` reverses only that order and never yields negative remaining units or reopened access.
- [ ] T8. After `revoke`, invocations return 401/422 and do not fall back to the currency budget (fail_closed), even with a funded budget.
- [ ] T9. No plaintext key appears in slog output, audit parameters, transition history or stored answers; replay material is gone after 15 min.
- [ ] T10. Concurrent diagnostic calls never exceed the quota (atomic allocation); a crash between Reserve and Finalize is recovered by `ExpireStale` without a double charge.
- [ ] T11. Diagnostic targets resolving to private, loopback or link-local addresses, DNS-rebinding targets, redirects, non-HTTPS URLs and non-allowlisted hosts are refused; `tools/call` is never sent.
- [ ] T12. A marketplace key presented to `/mcp`, `/api/v1/commerce/*` or another tenant's routes is refused without falling back to another principal.
- [ ] T13. With the ledger unavailable or `COMMERCE_DISABLED` set, asks get a retryable error and are not acknowledged.

## Rollback

Stage A is a single documentation file; revert the commit. For Stage B:
1. Unset `CREEM_MARKETPLACE_ENABLED`, which turns the route off. `COMMERCE_ACCEPT_DISABLED` / `COMMERCE_DISABLED` remain as broader switches.
2. Disable outstanding `mkt_` keys through `RetireEntitlementsForGrant`.
3. Revert the code. The additive tables and the `fail_closed` column can stay in place harmlessly, since the column defaults to false and preserves today's behaviour. No existing row or proposal digest is modified.
