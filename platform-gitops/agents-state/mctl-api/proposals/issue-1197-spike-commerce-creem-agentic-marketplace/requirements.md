# Spike: Creem Agentic Marketplace as a thin seller-access adapter over Commerce Core

## Context

Issue mctlhq/mctl-api#1197 (parent mctlhq/.github#427, workstream F3a, P1) asks for a research spike on selling one bounded MCTL capability through the Creem Agentic Marketplace. It must not add a billing microservice or an MCTL-owned marketplace. Creem would be merchant of record and the authority on orders and payments. MCTL would keep principal, tenant, scoped entitlement, policy, metering and audit. The owner decision of 2026-12-07 (GO_RESEARCH) authorizes research only. It forbids implementer runs, sandbox or live vendor calls, signup/KYC, store or product changes, charging and deployment. It also asks for a comparison between the existing "MCP Check" diagnostic pack and a one-time "MCTL MCP Builder" seller_access grant.

This proposal therefore covers Stage A of the issue: a source-pinned, read-only audit and contract mapping with an explicit GO/AMEND/DEFER recommendation. It also covers the design, written but not executed, of the Stage B offline-fixture adapter, so that a separately approved next step can start from a reviewed design. The audit is grounded in the existing commerce ledger in `internal/commerce` (terms, quotes, invocations, budgets, entitlements, allocations), the admin-only entitlement grant route in `internal/api/handlers_commerce_budget.go`, the HMAC verification precedent in `internal/zitadelhook/signature.go`, and the SSRF guard in `internal/netsafe`. It records the gaps this design must close: per-tenant-only invoice uniqueness, no top-up or reversal, fallback to the currency budget after retire, no API-key principal, and no webhook ingress.

## User stories

- AS the platform owner I WANT a source-pinned eligibility/readiness matrix and a GO/AMEND/DEFER recommendation SO THAT I can decide on Creem without any vendor call, signup or charge.
- AS the platform owner I WANT the MCP Check pack compared with an MCP Builder one-time grant SO THAT F0 (#428) can select ONE offer.
- AS a platform engineer I WANT an exact map of which `internal/commerce` and `internal/auth` primitives are reused and which gaps must be closed SO THAT Stage B does not duplicate Commerce Core or create a second identity plane.
- AS a security reviewer I WANT a negative-case test plan (duplicate grant, replay, cross-store/product/tenant, test/live isolation, refund races, SSRF, secret exposure) SO THAT any later adapter fails closed.
- AS a marketplace buyer agent (future, Stage C only) I WANT one narrowly scoped key that runs only the purchased diagnostic within its quota SO THAT I never reach the admin catalogue of api.mctl.ai.

## Acceptance criteria (EARS)

Stage A deliverable (this proposal's implementable scope):

- WHEN the Stage A audit document is produced THE SYSTEM SHALL cite every external contract by URL with an observed date and, for the Creem docs source, the pinned file blob SHA `bf980dc9966197c911c90befdbb29c3ebf73626b`. Each such SHA shall be marked "reverify at implementation".
- WHEN the audit names a reusable primitive THE SYSTEM SHALL cite the exact file and symbol (for example `commerce.Store.GrantEntitlement`, `commerce.Store.holdEntitlementUnit`, `zitadelhook.VerifySignature`, `netsafe`).
- WHEN the readiness matrix lists an external gate (invitation, store verification, product approval, payouts, legal/KYC under #429, SKU/economics under #428) THE SYSTEM SHALL mark it as one of "provider evidence", "owner-private, unverified" or "hypothesis", and never as an engineering acceptance.
- THE SYSTEM SHALL end the audit with exactly one recommendation from {REUSE_THIN_ADAPTER, REVISE, DEFER} for the adapter and one from {GO, AMEND, DEFER} for the next separately approved step, each with its blocking reasons.
- THE SYSTEM SHALL contain no store, account, order or personal identifiers, screenshots, or secret values in any artifact.

Stage B adapter design (recorded here and executed only after a separate owner GO):

- WHEN a `marketplace.grant.requested` request arrives THE SYSTEM SHALL verify HMAC-SHA256 over the raw request body against the configured signing secrets before parsing, and SHALL reject an invalid, missing or stale signature with no state change.
- IF the store id, product id, price, currency, order paid state, action, or test/live mode does not match the allowlisted Creem product mapping THEN THE SYSTEM SHALL refuse the ask and record an audit entry, and SHALL NOT create, top up or revoke any entitlement.
- WHEN the same `operationId` is received again with an identical canonical payload THE SYSTEM SHALL return the first recorded answer and perform no second grant.
- IF the same `operationId` is received with a different canonical payload THEN THE SYSTEM SHALL refuse it as an idempotency conflict and leave state unchanged.
- WHEN a `provision` ask is accepted THE SYSTEM SHALL create at most one marketplace grant per (agent, store, product), backed by exactly one `commerce_entitlements` row and one narrowly scoped key. The SYSTEM SHALL return only the declared env var names and values.
- WHEN a `top_up` ask is accepted THE SYSTEM SHALL add units to the existing grant exactly once per order allocation, and SHALL NOT mint a second key.
- WHEN a `revoke` ask is accepted (full refund or chargeback) THE SYSTEM SHALL disable the key and retire the grant's entitlements in one transaction.
- WHEN a `revoke_credit` ask is accepted THE SYSTEM SHALL reverse only the units of the affected top-up order, clamping at already-consumed quota, and SHALL NOT allow a negative balance to reopen access.
- WHILE a capability is marketplace-backed for a tenant THE SYSTEM SHALL refuse invocations once all its entitlements are retired, exhausted or expired. It SHALL NOT fall back to the currency budget, which is today's `holdEntitlementUnit` behaviour when `activePackages == 0`.
- IF an ask cannot be completed within 15 seconds THEN THE SYSTEM SHALL answer `pending`, finish durably, and report the result through the later result API. The first recorded answer wins.
- WHILE the request is a Creem test-mode ask THE SYSTEM SHALL NOT create a real entitlement or a live key, and SHALL use a separate signing secret and product mapping.
- THE SYSTEM SHALL store only a hash of any issued key. Plaintext key material may exist only as encrypted, short-lived replay material for an identical provision retry, and SHALL never appear in logs, traces, audit parameters or the transition history.
- IF the commerce ledger is unavailable or `COMMERCE_DISABLED` is set THEN THE SYSTEM SHALL answer with a retryable error and SHALL NOT acknowledge the ask (fail closed).
- WHEN the authenticated check endpoint is called with a valid marketplace key THE SYSTEM SHALL answer 2xx with no redirect. It SHALL expose only the purchased capability, and never the admin MCP catalogue or the OAuth-protected `/mcp` surface.
- IF a diagnostic target resolves to a non-public address, redirects, or is not on the target allowlist THEN THE SYSTEM SHALL refuse it using `internal/netsafe`, and SHALL only perform `initialize` and `tools/list` (never `tools/call`).

## Out of scope

- Any implementer run, sandbox or live Creem call, merchant signup/KYC, store or product creation or publication, support outreach, charging, payouts, or deployment.
- Pricing and quota numbers, which F0 #428 owns. Legal seller, KYC, payout and provider eligibility, which F1 #429 owns; its DEFER_NO_ELIGIBLE_RAIL stands until eligibility is confirmed.
- Changes to x402 testnet / #549 external payment rails, #346 Wallet research, or the #173 lifecycle and existing proposal digests.
- Turning on `FundsModeLive` in `internal/commerce` (it stays refused). Creem receipts enter as paid entitlements, not as live invocation-level settlement.
- A hosted recurring offer and subscriptions. Only one-time products are in scope, because Creem autonomous purchases are one-time only per the issue.
- A new service or repository. Roadmap manifest changes (normal review applies).

## Open questions

- Creem contract facts that could not be verified in this read-only run (no vendor or web calls were made): the webhook signature header format and timestamp tolerance, the exact `operationId`/order allocation fields, the result API path and its `marketplace:write` scope, retry schedule, and the current fees and geographic eligibility. All must be reverified against the pinned docs at Stage B.
- Store disposition (verification pending, Marketplace invitation unconfirmed) is owner-private and unverified. This spike claims neither approval nor rejection.
- MCP Check (#616 / PR #617) and x402 testnet code are not present in this repository. Grep for `x402` and `mcp-check` found nothing, and no matching service was found in `platform-gitops/services`. Their deployed location and production-readiness are unknown, so reuse is unconfirmed.
- Deployed mctl-api configuration could not be observed (`mctl_get_service_config admins/mctl-api` returned "service not found"). Whether `COMMERCE_DB_URL` is set in production and whether commerce routes are live is unknown.
- MCP Builder depends on #450/#451 (API-to-MCP) and #430 (MCP-to-App) outputs that live outside this repo. Their job/artifact contracts are unknown here.
- Does the marketplace key bind to a new per-buyer tenant, or to a shared "marketplace" tenant with per-grant isolation? This design assumes one dedicated, quota-only tenant per grant, which is the least-privilege choice.
