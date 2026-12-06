# Tasks: issue-450-spike-architecture-declarative-mcp-runti

This proposal is research only and stops at `proposed`. Tasks 1-3 complete the
spike review. Tasks 4 and later describe future slices; each needs a separate
owner GO and is not executed by this run or by an implementer on acceptance
of this proposal alone. No follow-up issues are created automatically.

- [ ] 1. Independent review of this proposal against #450 deliverables 1-6 —
  DoD:
  - The reviewer confirms each evidence-matrix row against its pinned repo, path and SHA.
  - Every `NOT_RUN` and `not observed` tag is kept as written.
  - Decision `SHARED_SDK` is accepted, revised or rejected in writing on #450, with the gitops commit and content digest of this proposal recorded.
- [ ] 2. Pin the external benchmarks (doc reading only, no API calls) (depends on 1) — DoD:
  - A table records release, licence, supported OpenAPI subset, inbound/outbound credential model and deployment model for each of:
    - AWS AgentCore Gateway OpenAPI target and outbound auth
    - FastMCP OpenAPI
    - IBM MCP Context Forge
    - Azure API Management MCP
    - the current mcp-go and official Go SDK releases
  - The S2 schema subset in design.md is confirmed or amended against it.
- [ ] 3. Owner decisions recorded on #450 (depends on 1) — DoD: answers to the requirements.md open questions:
  - host repository for `mcpdecl`
  - `mctl.ai/mcp` path and the legacy README link
  - tenant and quota for the portfolio release (labs is 25/25 Services)
  - content approval for both snapshots
- [ ] 4. S1a fixtures-only slice (depends on 3 and a separate owner GO) — DoD:
  - `mcpdecl` v1alpha1 schema with loader and validator: digest check, tool allowlist, effect=`read` only, JSON Schema subset.
  - Static resolver.
  - Stateless mcp-go server with middleware order host check, allowlist, tracing, limits, panic recovery, redaction.
  - `cmd/mcp-catalog`.
  - Two fixture definitions.
  - Tests T1-T8 pass locally. Nothing is deployed.
- [ ] 5. S1b gitops releases for the two catalogs (depends on 4 and owner GO) — DoD:
  - One base-service release per endpoint, with the definition and snapshot in `configMaps`.
  - `extraIngresses` path `/mcp` on the site host.
  - The image is pinned by digest.
  - Site releases are unchanged.
  - Rollback by git revert has been verified on a preview.
- [ ] 6. S2 bounded OpenAPI read-only adapter (depends on 4 and 2, owner GO) — DoD:
  - netsafe/egress extracted from mctl-telegram `internal/netsafe` and `internal/pa/egress` with their tests.
  - `mcpdecl lower` for the documented subset.
  - Synthetic OpenAPI 3.x fixture with at least two allowlisted operationIds.
  - Tests T9-T15 pass. No live upstream is used.
- [ ] 7. S3 protected endpoint (depends on 6, mctl-api#805 and #1062 live, owner GO) — DoD:
  - RFC 9728 metadata naming `https://api.mctl.ai`.
  - Offline JWKS verification of iss, aud and scope.
  - One `OAUTH_MCP_RESOURCES` entry.
  - Tests T16-T20 pass against a local authorization-server fixture.
- [ ] 8. S4 re-assessment (depends on 5) — DoD: managed operator-provisioned hosting gets a runbook. Self-service and the pooled runtime are re-decided with measured S1 resource use. S5 gateway reconsideration is left to #236 under its existing trigger.

## Tests

Future acceptance plan; none of these is executed by this run (all `NOT_RUN`).

Oracle and stop conditions:
- Oracle: exact expected JSON-RPC results and exact expected upstream HTTP requests, recorded by a local fixture server.
- Fixtures: local and in-process only. There are no real users, live targets, OAuth providers or production calls.
- Stop condition: any unexpected outbound request, any model call, or any secret appearing in output or logs fails the run immediately.

- [ ] T1. `initialize`, `tools/list` and `tools/call` over stateless Streamable HTTP return exactly the declared tools and snapshot data. No `Mcp-Session-Id` is required.
- [ ] T2. Two distinct catalogs are loaded in two processes. Neither lists or answers the other's tools. An unknown Host gets 404 with no tool list.
- [ ] T3. A cross-catalog resource or tool name is refused as "not found". The cache is keyed per endpoint, and no response is served from the other endpoint's cache.
- [ ] T4. The loader refuses each of these: a malformed definition, a digest mismatch, effect other than `read`, a schema outside the subset, and a duplicate tool id. The process does not start.
- [ ] T5. Malformed arguments are rejected before any resolver runs: a wrong type, an unknown property, an over-long string, or a pattern violation.
- [ ] T6. An oversized result is truncated with an explicit marker, or refused, per `maxResponseBytes`. Pagination cursors are opaque and bounded.
- [ ] T7. A panicking resolver yields a redacted error carrying the tool name only.
- [ ] T8. Zero model calls and zero outbound connections in S1. The second is asserted by a dialer that fails the test.
- [ ] T9. A forbidden operation (not allowlisted, or non-GET) is refused at lowering and at call time.
- [ ] T10. SSRF: each of these makes no request and fails with a redacted error:
  - an upstream resolving to loopback, link-local, private, cluster or IPv4-mapped addresses
  - a redirect
  - DNS rebinding between resolve and dial
- [ ] T11. An upstream timeout and an oversized upstream body are refused at the cap.
- [ ] T12. Upstream drift: a response not matching the declared schema fails closed. A new spec digest requires re-lowering.
- [ ] T13. Path and query mapping produces exactly the expected URL with correct escaping. No caller-controlled host, header or path is possible.
- [ ] T14. Outbound credentials come from a secretRef only. The inbound token never appears in the upstream request, logs or errors.
- [ ] T15. Unsupported constructs are refused by `mcpdecl lower` with a named reason:
  - remote `$ref`
  - body, header or cookie parameters
  - `deepObject`
  - `oneOf` in parameters
- [ ] T16. S3: valid token with iss=api.mctl.ai, aud=own resource and required scope is accepted. Each of these is refused: wrong aud, wrong iss, expired, missing scope, `alg` not pinned.
- [ ] T17. S3: two principals with different scopes see the scope-intersected tool lists.
- [ ] T18. S3: after JWKS key rotation, a removed `kid` is refused. A JWKS outage fails closed.
- [ ] T19. S3: RFC 9728 metadata is correct. CIMD and PKCE with an exact redirect are exercised against the fixture authorization server. A revoked principal is refused.
- [ ] T20. S3: a direct-host client works without the Cloudflare Portal.

## Rollback

This run changes only the proposal files. Rolling it back means rejecting or
reverting the proposal directory in mctl-gitops; no service, repository or
configuration was changed.

For future slices:
- S1b/S2/S3 releases are rolled back by a git revert of the release and its
  ConfigMap, which Argo CD syncs.
- Removing the release removes the `/mcp` extra ingress. The site releases
  serving `/` are never modified, so they are unaffected.
- A definition regression is reverted to the previous revision's ConfigMap,
  and the checksum annotation rolls the pod.

## Amendment for independent review (2026-12-02) — controlling review checklist

Before acceptance, reconcile original tasks 1–3 with #450 MP0 owner addendum and #451. Independent Claude/Antigravity reviewers must inspect all three documents and source rows on the exact PR HEAD/base, check the external SDK/vendor table with pinned sources (documentation only), resolve contradictions and report P1/P2/P3 plus PASS/CHANGES_REQUESTED/UNOBSERVABLE. Do not count an advisory PR check as an authenticated independent receipt. No automatic merge.

Revised S1a candidate (task 4, future separate GO): local fixtures only, one or two explicit tools per disjoint catalog, fixed typed resolver, no general JSONPath, no outbound/model calls; prove initialize/list/call, digest/schema and exact arguments, unknown host, cross-catalog/tenant/cache denial, request/response/concurrency bounds, no unexpected effects. No production, OAuth, OpenAPI or new repository. S1b preview and publication are separate owner decisions after routing, quota, TLS and disclosure/content approval.

Replace the old S2/S3 sequencing with MP2a shared synthetic tenant core + revision/CAS/reconciliation + controlled network egress BEFORE MP2b HTTP adapter, then MP2c projection; MP3a service credentials/resource isolation before MP3b per-user OAuth. Review tests for verified ingress/alias binding, grant revocation, fail-closed egress, isolation and tenant audit. Re-estimate MP2a/b/c, MP3a/b and MP5 with assumptions; do not claim tests ran. Forgejo dependency is conditional on #1169. Preserve #236 D6, #430/#412, first revenue and separate approvals. The review may require further revision; no implementer dispatch or grant decision is authorized.
