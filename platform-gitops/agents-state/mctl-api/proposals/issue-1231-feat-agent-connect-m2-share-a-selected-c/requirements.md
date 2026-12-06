# Agent Connect M2: share a selected Codex project context as a versioned MCP snapshot

## Context

Issue mctlhq/mctl-api#1231 (parent mctlhq/.github#453) asks for the first usable
Agent Connect sharing flow. A project owner works in their own native Codex
client. They select documents from the current project, such as README,
AGENTS.md, ADRs, requirements, chosen code or discussion summaries. They stage a
curated preview, and on a trusted web page they explicitly publish those exact
bytes to named, invited teammates. A teammate's own client (for example Claude)
then discovers the shared project through the MCTL Connect MCP endpoint. It
searches and reads the authorized source evidence and answers with the
teammate's own model. The server runs no model, retrieves only what was
published, and does no background export.

The issue freezes a shared M2/M3 contract (sections C0 to C17, owner decisions
of 2026-12-03). It splits delivery into slices S0-A, S0-B, S0-C, S0-D, M2-1 to
M2-6b and M2-G, posted in the first issue comment. The owner decided that this
coordination issue's proposal is a reference and is **not to be approved**:
each slice gets its own issue and DevLoop. So this proposal records how the
frozen contract maps onto the code at baseline `115b854`, and what the M2 slices
must deliver and prove. It does not redesign the contract.

## User stories

- AS a project owner using Codex I WANT to stage a selected set of current-project documents with their source identity, revision, path, section, classification, size and digest SO THAT I can see exactly what would be shared before anything leaves my control.
- AS a project owner I WANT to publish one staged snapshot to a named audience on a trusted page after a fresh sign-in SO THAT no model or tool call can share content on my behalf.
- AS a project owner I WANT to publish a new version, or unshare the whole project at once SO THAT teammates see only the current version and I can stop new reads immediately.
- AS an invited teammate with a live query grant I WANT to list, search and read the current published snapshot of a project through MCP SO THAT my own model can answer with verifiable citations.
- AS a teammate I WANT each response to tell original evidence apart from generated summaries, and to say plainly when evidence is insufficient SO THAT I do not mistake absence or summaries for authored fact.
- AS a platform operator I WANT the feature behind `COLLAB_SNAPSHOTS_ENABLED`, with no new service, database or LLM, and with content that the purge loop deletes SO THAT rollback is a flag flip and retention is bounded.

## Acceptance criteria (EARS)

Staging and publication
- WHEN the project owner calls `mctl_stage_collab_snapshot` with 1..20 documents (each at most 65536 bytes, at most 262144 bytes in total), 1..10 active audience members, `retain_days` 1..30 and an idempotency key THE SYSTEM SHALL store one `staged` row in `collab_snapshots` with a `csn_` id, a 32-hex salt, `base_version` = current MAX(version), the C4 manifest digest and per-document `source_id`/`content_sha256`/`size`/`lines`. It SHALL return `decide_url = https://connect.mctl.ai/collab/publications/{csn_}`.
- IF a document path, section or revision breaks a C6 rule, or content, path, section or revision matches the secretscan or collab screening profile THEN THE SYSTEM SHALL refuse with 422 `collab_unsafe_path` or `collab_prohibited_content`, naming only the document index and rule, and SHALL store nothing.
- IF the raw request body is not valid under `jcs.Canonicalize` (invalid UTF-8, a lone surrogate, duplicate keys, a BOM, trailing bytes, depth over 32) THEN THE SYSTEM SHALL refuse with 400 `collab_invalid` before any decoder or store call. This applies on the Connect `/mcp` POST and on the REST stage and search routes.
- IF a `/mcp` POST body exceeds 2 MiB THEN THE SYSTEM SHALL answer HTTP 413 `collab_content_too_large` itself, before mcp-go.
- WHEN a stage is replayed with the same `(created_by, key)` and the same request digest THE SYSTEM SHALL return the stored record marked `replayed`. IF the request digest differs THEN THE SYSTEM SHALL return `ErrIdempotencyConflict`.
- WHILE the project already has 3 live stages, or 20 stages in the last 24h THE SYSTEM SHALL refuse a new stage with `collab_limit_snapshots`.
- WHEN only the project owner opens the publication page after a fresh sign-in THE SYSTEM SHALL show every manifest field (salt included), each audience member with query-grant state, the replaced version, retain-until, the manifest digest, per-document metadata and full content. Control, format, bidi and line-separator characters SHALL render as `<mark>U+XXXX</mark>`, with the no-recall statement shown.
- WHEN the owner presses `publish` THE SYSTEM SHALL, inside one `withFence` transaction, require all of: signer is the owner with current tenant role `owner`; project not archived; row `staged` and unexpired; stored and recomputed manifest digest equal the shown one; `base_version` equals MAX(version); every audience member active with the recorded `invitation_id`. It SHALL then mark the previous published row `superseded`, delete its documents, call `snapshotEnded`, assign `version = MAX+1` and append an event.
- IF any publish precondition fails THEN THE SYSTEM SHALL publish nothing and return the specific refusal (`ErrStateConflict`, `ErrDigestMismatch`, `ErrExpired`, `ErrArchived`, wrong signer, role unavailable, `ErrBusy`).
- THE SYSTEM SHALL offer no MCP tool and no REST route that publishes.

Reading
- WHEN a principal calls list, get, search or read THE SYSTEM SHALL release content only if all hold, evaluated after the project row lock: the caller has a live `agent.context.query` grant (active, unexpired, owner role current); the snapshot is `published` and within `retain_until`; the caller is in its audience with an unchanged membership `invitation_id`. The project owner reads their own current snapshot through the same routes.
- WHEN a grantee reads THE SYSTEM SHALL return `provenance` (`original`, `excerpt`, `summary`), `content_is_untrusted_data: true`, the `SnapshotRef{snapshot_id, version, manifest_digest}`, `grant_id`, `authority_revision` and `audience_count`. It SHALL NOT return audience principals, salt, `base_version` or stages.
- WHEN search finds no match THE SYSTEM SHALL return `matches: []` and `insufficient_evidence: true`.
- IF a read, role lookup or busy condition fails for any candidate THEN THE SYSTEM SHALL fail the whole call, and never return an empty or shorter list or `insufficient_evidence`.
- WHEN a source is read with a line range THE SYSTEM SHALL return exactly those lines with `Complete=false`, after recomputing `content_sha256` from the stored bytes. IF the digest differs THEN THE SYSTEM SHALL release nothing (`ErrDigestMismatch`).
- IF the caller is a non-member, a member outside the audience, holds a revoked or expired grant, was removed and rejoined, or the project is archived, or the owner role was lost, THEN THE SYSTEM SHALL deny with the C14 precedence (project not found, `collab_snapshot_not_found` or `collab_access_denied`). An unreadable owner role SHALL be 503 `collab_role_unavailable`.

Revocation, update and unshare
- WHEN a revoke, member removal or leave, archive or unshare call has returned success THE SYSTEM SHALL let no release that linearizes later succeed. Release and revocation hold the same `collab_projects` row lock.
- WHEN the owner calls `mctl_unshare_collab_snapshot` THE SYSTEM SHALL, in one de-escalation fence with no slot and no lock timeout, move the published row to `unshared` and every staged row to `discarded`, and delete all their documents. A repeat call SHALL return an empty result.
- WHILE a snapshot is superseded, unshared, discarded or expired THE SYSTEM SHALL serve no content from it. Version numbers SHALL never be reused.
- WHEN the hourly purge runs THE SYSTEM SHALL delete documents of expired stages, expired publications and archived projects, whether or not the feature flag is on. A never-created table SHALL be a clean no-op; any read error SHALL be reported.

Packaging and safety
- WHILE `COLLAB_SNAPSHOTS_ENABLED` is not exactly `"true"`, or Connect is not ready, or decide pages are not configured THE SYSTEM SHALL create no new table, route, tool or page kind (11 tools, 14 routes, five M1 tables).
- WHILE snapshots are mounted THE SYSTEM SHALL expose exactly 17 Connect tools and 20 collab REST routes.
- THE SYSTEM SHALL keep content, path, section, revision label, salt, query and snippet out of audit rows, `collab_events.detail`, logs, spans, metrics and error strings.
- THE SYSTEM SHALL return instruction-like content verbatim as data and act on none of it.

## Out of scope

- M3 (mctl-api#1232): `agent.question.ask`, `collab_requests`, inbox, replies. S0 slices only add the M3 seams (`WithInbox`, `EnableAskOperation`, `SnapshotGate`, `snapshotEnded` stub).
- Any server-side model execution, embeddings or vector store, background export, scraping of Codex history or memory, a local bridge/daemon/CLI, provider credential transfer, paid fallback.
- Automatic sharing of new files or conversations; recalling content that has already been delivered.
- Enabling the flag in production, the M2 release, activation and the M4 real two-client pilot. Each needs its own owner GO. M2-G is an ordinary mctl-gitops PR and is not part of this repository.
- Reuse of WorkItems, intents, execution requests or context snapshots (rejected in reuse audit C0.1).
- Approving this coordination proposal: per the owner decision of 2026-12-03 it is a reference only.

## Open questions

- The Codex tool-argument probe (20 documents, 262144 bytes, non-ASCII, CRLF) gates M2-1 and M2-5 approval and is not recorded yet. If Codex cannot carry that size, the C11 limits or chunked staging need a contract amendment. The proposal assumes the C11 limits hold.
- Whether the native Codex client renders a returned `decide_url` as a clickable link is unconfirmed (same probe). The design assumes the owner can open it in a browser.
- The deployed mctl-api values were read at slightly different line numbers than the issue cites (`COLLAB_ENABLED` at `mctl-api.yaml:481`, `COLLAB_DB_URL` at `:495`, not `:480`/`:494`). The content matches, so this is drift only. Slice issues should re-pin.
- Whether `docs/collaboration.md:155-158` (stale revision rule) is fixed in S0-A, as planned, or earlier is a sequencing detail with no design impact.
