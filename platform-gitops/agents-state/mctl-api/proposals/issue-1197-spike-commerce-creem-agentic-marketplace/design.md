# Design: issue-1197-spike-commerce-creem-agentic-marketplace

## Current state

### Commerce Core (`internal/commerce`)

- `types.go`: the ADR 020 ledger types. These are terms (`ctm_`), quotes (`cq_`), invocations (`inv_`) and integer `Money` with a checked-in ISO 4217 exponent table. Funds modes are `simulated` and `live`, and `FundsModeLive` "is refused everywhere in the milestone". The five facts (outcome, charge, payment, settlement, usage) are stored apart, and the package is explicitly a sibling of `internal/usage` that is never summed with platform expense.
- `types.go` `Entitlement` / `GrantEntitlementInput`: "a purchased finite service package of capability executions backed by an external verified invoice payment". It has fields `total_units`, `remaining_units`, `reserved_units`, `invoice_ref`, `payment_status`, `granted_by`, `status` (`active|retired`) and `expires_at` (at most 10 years). `EntitlementAllocation` records one unit per invocation (`held|captured|released`).
- `store.go` schema: `commerce_entitlements` has a UNIQUE index `commerce_entitlements_invoice ON (tenant_id, invoice_ref)`, so an invoice is unique per tenant, not globally. `commerce_entitlement_allocations` has a UNIQUE index on `invocation_id`.
- `store.go` `GrantEntitlement`: requires active terms for the capability and inserts with `payment_status='paid'`. A duplicate `(tenant, invoice_ref)` maps to `ErrEntitlementConflict`. `RetireEntitlement` only flips `status` to `retired`. There is no top-up, partial reversal or unit adjustment.
- `budget.go` `holdEntitlementUnit` (called from `Reserve`): takes the soonest-expiring active entitlement `FOR UPDATE` and moves one unit from remaining to reserved. `captureEntitlementUnit` and `releaseEntitlementUnit` settle it. **If no active package exists (`activePackages == 0`, which includes "all retired"), it returns nil and execution falls back to the currency budget.** For a revoked marketplace grant, that would reopen access through any budget the tenant has.
- `budget.go` `PaymentAuthorizer` / `SimulatedAuthorizer` with durable `commerce_payment_operations` keyed by an operation key. `dispatch.go` `DispatchSigner` (ed25519) signs the dispatch authorization.
- `receipt.go` `ReceiptOf`: a receipt projection with `PolicyDecisionRef`.

### HTTP and MCP surface

- `internal/api/router.go` lines 1421-1455: `/api/v1/commerce/...`. Entitlements are under `/commerce/tenants/{tenant}/entitlements` (POST grant, GET list/one, POST `/retire`, DELETE).
- `internal/api/handlers_commerce_budget.go` `GrantCommerceEntitlement`: **admin-only** (`requireCommerceAdmin`). It audits as `commerce-entitlement-grant` at `RiskHigh`. There is no machine/webhook path to grant.
- `internal/api/handlers_commerce.go`: `requireCommerceTenant`, `refuseIfAcceptDisabled` (`COMMERCE_ACCEPT_DISABLED`, mctl-api#570), and `writeCommerceError` mapping `ErrEntitlementConflict` to 409 and exhausted/expired to 422.
- `cmd/api/main.go` ~623-647: the ledger is enabled by `COMMERCE_DB_URL` (or `AUDIT_DB_URL`). The kill switches are `COMMERCE_DISABLED` (all routes 503) and `COMMERCE_ACCEPT_DISABLED`.
- `internal/mcp/commerce.go`: read-only MCP tools (`toolGetCommerceBudget`, `toolListCommerceInvocations`, `toolGetCommerceReceipt`).
- `/mcp` (router.go ~1512) sits behind the existing auth middleware (OAuth/JWT/GitHub chain).

### Credentials and webhooks

- `internal/auth/agent.go`: `art_` agent run tokens resolved by `AgentRunResolver`. They are bound to execution/work item/scope and are not usable as a customer API key. There is no API-key principal type for external buyers.
- `internal/auth/refreshstore/postgres.go`: refresh tokens stored as `token_hash BYTEA`, which is the hashing precedent for any issued key.
- `internal/zitadelhook/signature.go` `VerifySignature`: HMAC-SHA256 over `"<unix>.<body>"`, multiple keys for rotation, tolerance, and future-timestamp refusal. It is the in-repo precedent for raw-body webhook verification. `handlers_github_webhook.go` (`/api/v1/webhooks/github`) is a second precedent.
- `internal/netsafe/netsafe.go`: `ErrNonPublic` and `ErrTooLarge`, a dialer-level guard against non-public destinations. It is reusable for SSRF/DNS-rebinding protection of any diagnostic target.

### Not present in this repository

- No x402, MCP Check (#616 / PR #617), Creem or marketplace code (grep for `x402|mcp-check|mcpcheck|creem|marketplace|seller_access` over `*.go` returned nothing).

Deployed state checked:
- `mctl_get_service_config(team=admins, service=mctl-api)` returned "service not found: admins/mctl-api". The deployed tenant/config of mctl-api was not observable through this tool. This is a gap, not an absence.
- `$MCTL_GITOPS_ROOT/services/*/`: listed. There is no `mctl-api` directory under the listed tenants, and no MCP Check or x402 service (only `argocd-mcp`, `coolify-mcp`, `projects-mcp` match "mcp").
- grep for `COMMERCE` under `platform-gitops/services` returned nothing, so whether commerce is enabled in production is unknown.
- No Creem docs or vendor endpoints were fetched (research-only mandate; no vendor calls). External contract facts come from the issue text and must be reverified.

## Proposed solution

### Recommendation

- Adapter: **REUSE_THIN_ADAPTER** on engineering grounds. Commerce Core already has the right shape, a paid finite entitlement with per-invocation allocation and audit. The gaps are bounded and listed below.
- Next step: **AMEND**. Proceed only to Stage B offline signed fixtures after a separate owner GO. **DEFER** Stage C (live) until all of the following hold: store verification, Marketplace invitation, product approval, #429 eligibility (currently DEFER_NO_ELIGIBLE_RAIL) and the F0 #428 SKU choice.
- Offer comparison: recommend the **MCP Check diagnostic pack** as the first marketplace SKU. **MCP Builder** is a better fit for a separately gated hosted or recurring offer. It needs long-running jobs, artifact custody, GitHub delivery authority and #450/#451 runtime outputs that are not in this repo. A one-time seller_access grant cannot naturally express a refund for an already-delivered source bundle.

### Stage A deliverable

Add one document, `docs/commerce/creem-agentic-marketplace-spike.md`, with these sections:
1. Pinned sources table: URL, observed date, blob SHA where known, and "reverify" flag.
2. Eligibility/readiness matrix. Rows: invitation, store review, open risk review, Marketplace enabled, product category (automated SaaS vs bespoke), fees, geography, payouts, legal seller (#429), SKU/economics (#428), buyer discovery API/CLI, autonomous purchase rollout. Columns: status, evidence class (provider evidence / owner-private unverified / hypothesis), and owner issue.
3. Contract mapping table: each Creem concept (store, listing, product, order, grant, operation, action) mapped to a local record and invariant.
4. Code-path reuse/gaps (this section).
5. Order-to-grant-to-use-to-refund sequence, plus the MCP Builder variant.
6. Economics: every number either measured or explicitly "unknown" (fee/margin per pack, fulfillment latency, quota consumption, refund rate, discovery).
7. Negative-case test plan.
8. Recommendation.

No code change in Stage A.

### Stage B adapter design (after separate owner GO; offline fixtures only)

The adapter is a new package `internal/commerce/creem` plus one handler, `internal/api/handlers_creem_marketplace.go`. It is not a new service.

1. **Ingress**: `POST /api/v1/commerce/marketplace/creem/grant-requests`. It is outside the user auth middleware, like `/api/v1/webhooks/github`, and is authenticated only by signature. The handler reads the raw body, capped in size, and verifies HMAC-SHA256 with a helper modeled on `zitadelhook.VerifySignature` (multiple secrets for rotation; separate secret sets for test and live). It then parses with `DisallowUnknownFields` and checks the store allowlist, the product to (capability_id, units, price, currency) mapping, the order paid state, the action enum and the deadline. Disabled unless `CREEM_MARKETPLACE_ENABLED` is set; `COMMERCE_DISABLED` also disables it.
2. **Durable idempotency**: a new table `commerce_marketplace_operations`. The primary key is (provider, mode, operation_id). It also holds a canonical payload digest, action, order_ref, phase (`received|pending|answered|refused`), the answer JSON (with secrets redacted), `deadline_at` and timestamps. Under the same `withTx` advisory lock pattern as `budgetLockKey`:
   - identical replay returns the stored answer;
   - a digest mismatch refuses with `idempotency-conflict`.
   A second table, `commerce_marketplace_orders`, has a UNIQUE index on (provider, mode, order_ref, allocation). It closes the per-tenant-only `commerce_entitlements_invoice` gap and stops `checkout.completed` and `grant.requested` from both granting.
3. **Grant mapping**: `commerce_marketplace_grants` with columns (grant_id `cmg_`, provider, mode, store_id, product_id, agent_ref, tenant_id, capability_id, key_hash, key_status, created_at, revoked_at). It is UNIQUE on (provider, mode, store_id, product_id, agent_ref). `provision` creates a dedicated quota-only tenant principal (no members, no workspace resources) and calls `GrantEntitlement` with `InvoiceRef = "creem:<mode>:<order_ref>"`. `top_up` adds a new entitlement row for the same tenant and capability with the top-up order as `invoice_ref`, so the existing allocation logic consumes units in expiry order and no new key is minted.
4. **Reversal primitives in `internal/commerce`**:
   - `RetireEntitlementsForGrant` (revoke) retires every entitlement of the grant and disables the key in one tx.
   - `ReverseEntitlement(invoice_ref)` (revoke_credit) sets `remaining_units = 0` for that top-up only. Consumed units stay captured; the balance never goes negative, and units already held are released to nothing.
   - A new column `commerce_entitlements.fail_closed BOOLEAN DEFAULT false`, set for marketplace grants. `holdEntitlementUnit` then returns `ErrEntitlementExhausted` instead of falling back to the budget when every package for a fail-closed (tenant, capability) is retired. This is an additive, backward-compatible change: the default keeps today's behaviour.
5. **Key handling**: the prefix is `mkt_`. A random 32-byte secret is stored only as SHA-256 in `key_hash`, following the `refreshstore` precedent. A new `MarketplaceKeyResolver` in `internal/auth` mirrors the `AgentRunResolver` routing by prefix. It yields a `User` bound to the grant's tenant and is permitted only on the diagnostic route and check route. It never reaches `/mcp` or `/api/v1/commerce` admin routes and never falls back to another principal. For an identical provision retry, the plaintext is kept encrypted (Vault transit or an AES-GCM key from env) for at most 15 minutes and then deleted. Keys are redacted in audit `Parameters`, slog and the transition history.
6. **Timing**: work is done synchronously when it completes under 15 s; otherwise the ask is answered `pending` and finished by a background worker. This uses the existing `ExpireStale` cron style as the reconcile pattern. Results go to the Creem result API with a least-privilege `marketplace:write` key from Vault. The first recorded answer wins. Deadlines are 24 h for provision, 2 h for top-up and 10 min for test asks; test asks are answered synchronously only, against fixture capability ids, and never touch live tables or mode.
7. **Diagnostic surface**:
   - `GET /api/v1/marketplace/check` is the cheap authenticated check: 2xx, no redirect.
   - `POST /api/v1/marketplace/diagnostics` runs MCP Check against an allowlisted HTTPS target through `netsafe`. It performs `initialize` and `tools/list` only: no `tools/call`, no credentials forwarded, no redirects, and a bounded body and time.
   - Each run passes through `Reserve` / `Finalize` so usage is atomic and audited.
   - Whether the actual MCP host supports bearer keys is a Stage B verification item.
8. **Refund races and ordering**:
   - A `revoke` for an order with no grant yet is recorded as a tombstone. A later `provision` for that order is then refused.
   - Out-of-order `top_up` before `provision` answers `pending` until the provision lands or the deadline passes, then refuses.
   - Partial refunds produce no grant ask. They go to a manual reconciliation queue (audit entry plus incident), never automatic unit changes.

### Order sequence (MCP Check)

Creem order paid -> `marketplace.grant.requested{provision}` -> signature and allowlist check -> operation row -> order row -> grant row + dedicated tenant + entitlement(units) + `mkt_` key hash -> answer with env names (e.g. `MCTL_API_KEY`, `MCTL_BASE_URL`) -> buyer calls check -> buyer runs diagnostic (Reserve -> netsafe-guarded initialize/tools/list -> Finalize, one unit captured) -> refund -> `revoke` -> key disabled + entitlements retired (fail_closed) -> further calls 401/422.

The MCP Builder variant adds: an approved OpenAPI upload -> governed async build job (#450/#451) -> poll -> artifact (source bundle or GitHub delivery). Additional gaps for Builder: job store, artifact storage and expiry, GitHub delivery authorization, and refund after delivery. These are the reasons it is not recommended as the first marketplace SKU.

## Alternatives

1. **Separate billing microservice / Creem-specific service.** Dropped: the issue and owner direction forbid it. It would duplicate Commerce Core's ledger, idempotency and audit.
2. **Map Creem payments onto `FundsModeLive` invocation-level settlement via a `PaymentAuthorizer`.** Dropped: Creem is a prepaid one-time order, not per-invocation authorization. Live funds mode is refused milestone-wide, and this path would collide with the #549/x402 scope.
3. **Reuse the admin `GrantCommerceEntitlement` route from a Creem-side automation.** Dropped: it requires an admin credential held outside MCTL. It has no signature, replay or test/live separation, keeps per-tenant-only invoice uniqueness, and has no key issuance.
4. **Use OAuth clients instead of API keys.** Deferred: the Creem seller_access contract delivers env-var keys. OAuth may remain the right path for human buyers; it needs re-evaluation if Creem adds OAuth delivery.

## Platform impact

- Stage A: documentation only. No migration, no runtime change.
- Stage B (gated):
  - Additive tables (`commerce_marketplace_operations`, `_orders`, `_grants`) and one additive column (`commerce_entitlements.fail_closed DEFAULT false`), all through the existing idempotent `CREATE ... IF NOT EXISTS` schema in `store.go`.
  - Existing entitlement behaviour is unchanged for non-marketplace rows.
  - One new unauthenticated-by-user, signature-authenticated route, default off.
  - MCP tool count unchanged (no new MCP tool, so `server_test.go` needs no change).
- Risks and mitigations:
  - Double grant: mitigated by the operation PK plus the global order UNIQUE index.
  - Revoke reopening access: mitigated by `fail_closed`.
  - Key leakage: hash-only storage, 15-min encrypted replay, redaction tests.
  - SSRF: `netsafe`, allowlist, no redirects, no `tools/call`.
  - Test asks granting real access: separate secrets, mapping and mode column.
  - Vendor contract drift: pinned SHA plus reverification at implementation.
  - Commerce unavailable: fail closed and never acknowledge.
- Kill switches: `CREEM_MARKETPLACE_ENABLED` (route off), the existing `COMMERCE_DISABLED` and `COMMERCE_ACCEPT_DISABLED`, and a per-grant key disable.
- Resource impact: negligible (low-volume webhook and small tables).
