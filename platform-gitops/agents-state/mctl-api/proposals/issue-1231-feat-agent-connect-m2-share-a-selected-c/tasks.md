# Tasks: issue-1231-feat-agent-connect-m2-share-a-selected-c

Each numbered task is one slice PR, built from its own worktree with its own
issue (body = slice text plus the frozen contract verbatim and the pinned SHA).
Gates for every PR:
- CI green.
- Claude review on the current head.
- Independent security review with a mutation table for S0-A, S0-B, M2-1, M2-2, M2-4 and M2-6a.
- golangci-lint and gosec clean, `Agent:` commit trailer.
- `go test -p 1 ./...`; `TestPG*` run with `COLLAB_E2E_REQUIRE_DB=1`, and the
  pass/skip counts recorded.

The Codex tool-argument probe result must be recorded before M2-1 and M2-5 are
approved.

- [ ] 1. S0-A store foundations (`internal/collab`): C16 types and C11 constants; every C14 error with `collabErrorCode` rows and openapi codes; store-owned allowlist and `EnableAskOperation`, also checked in `ConfirmGrant`; `fence.go` (`withFence` bounded/de-escalation, `withAskFence`, `accessInTx`, `requireGrantInTx`, `requireOwnerInTx`, `fenceHook`); `gate.go` fail-closed; options applied before `ensureSchema`; feature-DDL seam; `snapshot_hooks.go` no-op; `csn_`/`creq_` ids; fix `docs/collaboration.md:155-158`. — DoD: no new route, tool or table; existing tests unchanged apart from error-map rows; `Access`/`accessInTx` give the same answer for every reason.
- [ ] 2. S0-B seams and transport (depends on 1): `Options.CollabSnapshots`/`mountSnapshots` stubs; per-feature route and tool lists with pins (14/11 plus 0); `EnableConnectSnapshots` panics after the registry is built; table-driven decide_url for `/collab/publications/csn_`; `connectCall` 20s deadline with `collab_response_too_large` and `collab_transport_timeout`; `/mcp` POST wrapper with a 2 MiB `MaxBytesReader` (413 `collab_content_too_large`) and `jcs.Canonicalize` (400 `collab_invalid`). — DoD: features off = 11 tools, 14 routes; the PR states that it hardens M1 Connect.
- [ ] 3. S0-C decide-page refactor (depends on 1): generic `collabPageKind`/`collabPageRecord`; marked block builder; `Publications` option stub; fixed per-operation grant sentence. — DoD: invitation/grant golden digests unchanged; existing page tests pass.
- [ ] 4. S0-D pure functions (depends on 1): `digest.go`, `paths.go`, `screen.go`, `validate_snapshot.go`. — DoD: C4 golden vector byte for byte (`src_db837eec4bf9b1c360d4a56c12cd6ca0`, `sha256:cf735e9f...d7b3`); every C6 rule has a positive and a negative case.
- [ ] 5. M2-1 snapshot store, write side (depends on 1, 4; probe recorded): `schema_snapshot.go` (two tables, constraints, partial unique index); `StageSnapshot`, `GetSnapshotPreviewFor`, `PublishSnapshot`, `DiscardSnapshot`, `UnshareProject`, `PurgeSnapshotContent`. — DoD: every C7 step-4 check is under `withFence`; the C13 replay rules hold; no path, content or salt in `collab_events`.
- [ ] 6. M2-3 REST surface (depends on 2): six routes, raw-body checks, owner/grantee views, audit rows, OpenAPI. — DoD: route count 20 when mounted; no publish route.
- [ ] 7. M2-4 publication page (depends on 3): `publicationPageKinds`, full-content preview, publish/discard with the shown digest, specific refusal messages, redacted audit. — DoD: non-owner gets the byte-identical not-found page; changed-since-shown is detected.
- [ ] 8. M2-5 MCP tools (depends on 2; probe recorded): six tools, literal annotations, the description wording, decide_url required on stage. — DoD: exactly 17 tools when enabled, 11 when not; no tool reaches `/collab` pages or publishes.
- [ ] 9. M2-2 snapshot store, read side (depends on 5): `currentForReader`, `ListSnapshots`, `GetSnapshot`, `SearchSnapshot`, `ReadSource`; interface assertions. — DoD: a grantee never sees audience, salt, base_version or stages; a failed read is never an empty result.
- [ ] 10. M2-6a wiring (depends on 5-9): exact-`"true"` flag; one `cmd/api` seam in the C1 order (the handler is built after Enable*); hourly purge whenever the store exists; helm default `"false"` with a render golden. — DoD: boot tests for flag off, flag on with pages, and flag on without pages pass through the real seam.
- [ ] 11. M2-6b end-to-end and docs (depends on 10; closes #1231): fake-OIDC page test; real-Postgres two-user flow; `docs/collaboration.md`; coverage matrix of #1231 acceptance bullets to test names. — DoD: every acceptance bullet maps to a named passing test.
- [ ] 12. M2-G (mctl-gitops PR, outside this repo; depends on 11): rehearsal asserts five or seven tables; `COLLAB_SNAPSHOTS_ENABLED: "false"` set explicitly in `bootstrap/templates/mctl-platform/mctl-api.yaml`; smoke script and runbook; fix the stale ingress comment. — DoD: the rehearsal is shown red on a wrong expectation. Enabling the flag is a separate PR with its own owner GO.

## Tests

- [ ] T1. PG two-user, two-document acceptance: the owner stages via MCP and publishes on the page; the grantee lists, searches and reads both documents with citations that verify; the withheld fact gives `insufficient_evidence`.
- [ ] T2. Denials: unrelated principal, wrong project, member outside the audience, revoked grant, expired grant, removed and rejoined member, archived project, owner role lost, unreadable role (503), altered stored byte (`ErrDigestMismatch`), wrong expected digest, unauthorized update, direct raw read of a superseded or unshared pin.
- [ ] T3. Revocation fence: `fenceHook` races, both orders, for revoke vs read and for unshare vs publish; after revoke returns, no later release succeeds; run with `-race`.
- [ ] T4. Pool saturation at `pool_max_conns=4`: bounded fences held; revoke and unshare still succeed; excess releases get `ErrBusy` (mutation: remove the global slot).
- [ ] T5. Versioning: version monotonic, never reused after unshare; `base_version` conflict; concurrent publishes give one published row; unshare with one published and three stages deletes all documents; idempotent stage and publish replay rules.
- [ ] T6. Limits at the limit and one above: documents, per-document and total bytes, audience, 3 live, 20 per 24h, search query and snippet, list cap with `truncated`.
- [ ] T7. Raw input: a lone surrogate and an invalid UTF-8 byte through `/mcp` `tools/call` and through REST are refused before any store call; an oversize body gets 413 with the code; loopback overflow and timeout are errors.
- [ ] T8. Content policy: every C6 path and screening rule; the `sk-` negatives (`docs/task-breakdown-for-implementation.md`, etc.); error strings never contain the input.
- [ ] T9. Redaction: sentinels in content, path, section, revision, salt and query never appear in audit, events, logs or errors; a grantee response never contains another grantee's `prn_`.
- [ ] T10. Provenance and injection: `summary` and `excerpt` provenance preserved; instruction-like content returned verbatim; partial line read gives `Complete=false` and exact lines.
- [ ] T11. Page fidelity: script is inert; bidi, zero-width, CR and a leading newline are visible or preserved; a changed block or line changes the digest; 256 KiB renders.
- [ ] T12. Boot and schema: flag off gives 11 tools, 14 routes, five tables; flag on gives 17, 20 and seven; the upgrade test applies prior DDL then `ensureSchema`; purge runs with the flag off and is a no-op without tables; a failing purge read is reported.
- [ ] T13. Each PR carries a mutation table naming the failing test for every removed check (lock, effective state, expiry, audience instance, digest, role, signer, flag).

## Rollback

- Per slice: revert the slice PR. S0 slices add no reachable surface, so a revert
  is safe while the flag is off.
- Runtime: set `COLLAB_SNAPSHOTS_ENABLED` to `"false"` in mctl-gitops and bump
  the ROLLOUT_MARKER. Tools, routes and the page kind disappear, stored content
  becomes unreadable, and the hourly purge keeps deleting expired content. An
  owner who needs deletion sooner archives the project, which purge then clears.
- Schema: the new tables stay; the DDL is append-only and harmless beside older
  replicas. Do not drop the tables while content is retained.
- If `COLLAB_ENABLED` is turned off or the image is downgraded below the feature,
  no purge runs. The runbook requires restoring a purging configuration before
  retention ends, or an owner-approved manual delete of the
  `collab_snapshot_documents.content` rows.
- Already-delivered content cannot be recalled; rollback stops only new releases.
