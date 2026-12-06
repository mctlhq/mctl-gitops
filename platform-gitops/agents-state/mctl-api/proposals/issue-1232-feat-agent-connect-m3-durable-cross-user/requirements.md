# Agent Connect M3: durable cross-user agent inbox, questions and replies over MCP

## Context

Issue mctl-api#1232 (epic mctlhq/.github#453) asks for an asynchronous, auditable question/reply channel
between two principals' native MCP clients. A member of a collaboration project (the sender, e.g. Alice in
Claude) asks the project owner (the recipient, e.g. Bob in Codex) a question pinned to the owner's current
published snapshot (M2, mctl-api#1231). The recipient lists the inbox, claims, reads the question and the
permitted snapshot, stages a cited reply, and approves it on a trusted decide page. Only then can the sender
read it. The reverse direction is a second project owned by the other user. The server executes nothing: no
push, no automatic claim, no autonomous inference, no fallback provider.

The owner froze a shared M2/M3 contract (v2, sections C0-C17 of the issue) on 2026-12-03: new tables in
`mctl_collab` (no WorkItem reuse), a separate `agent.question.ask` operation, every reply approved on the
trusted page, current snapshot version only. This proposal translates that contract for the M3 slices into
requirements, design and tasks. **Per the owner decision, this investigator proposal is a reference for the
coordination issue and is not to be approved or implemented as one unit**; implementation goes one PR per
slice (M3-1, M3-3, M3-4, M3-5, then M3-2, then M3-6, M3-G), each behind its own review and an explicit GO.

## User stories

- AS a project member with live `agent.context.query` and `agent.question.ask` grants I WANT to ask the project
  owner a question bound to the current published snapshot SO THAT the answer is grounded in content I am
  already allowed to read.
- AS a project owner (recipient) I WANT a recipient-bound inbox with metadata only, explicit claim/start and a
  reply staged for my own approval SO THAT nothing leaves my project without my explicit human decision.
- AS a sender I WANT a status call that distinguishes pending, claimed, running, awaiting approval, completed,
  refused, cancelled, unavailable, expired, outcome_unknown and authority_lost SO THAT I never retry blindly
  after an ambiguous result.
- AS a project owner I WANT a revoke, member removal, archive or unshare to void every request in flight SO THAT
  no reply is released after I withdraw authority.
- AS a platform operator I WANT the inbox dark behind `COLLAB_INBOX_ENABLED` and audit rows that carry metadata
  only SO THAT rollback is a flag flip and no content leaks into logs.

## Acceptance criteria (EARS)

Admission and authorization
- WHEN a sender calls `mctl_ask_collab_question` THE SYSTEM SHALL admit the request only if predicate R holds
  in one fence: sender has an active unexpired `agent.question.ask` grant AND an active unexpired
  `agent.context.query` grant on the project, the project is not archived, the owner holds the current tenant
  role `owner`, and the pinned SnapshotRef is current for the sender (in the audience, unchanged
  `invitation_id`).
- THE SYSTEM SHALL record on each request the sender, the recipient (= stored `owner_principal`), both grant
  ids, `authority_revision`, the SnapshotRef `{snapshot_id, version, manifest_digest}`, hop, deadline and the
  idempotency key.
- IF the caller is neither owner nor member of the project THEN THE SYSTEM SHALL answer
  `collab_project_not_found`; IF the caller is not bound to a request id THEN THE SYSTEM SHALL answer
  `collab_request_not_found` byte-identical to an unknown id.
- IF `agent.question.ask` is requested, confirmed or decided while the inbox is not mounted THEN THE SYSTEM SHALL
  refuse it with `operation_not_allowed` (`RequestGrant`, `ConfirmGrant`, `Access`, `accessInTx` all check);
  `RevokeGrant` SHALL never be gated.
- THE SYSTEM SHALL never accept a sender, recipient, grant, revision, parent request or delegation from tool
  arguments; identities come only from the authenticated caller and stored rows.

Lifecycle and fencing
- WHEN any transition (ask, claim, start, stage reply, approve, reject, refuse, cancel, status, inbox) runs THE
  SYSTEM SHALL take the project row `FOR UPDATE` in one READ COMMITTED transaction (`withFence`), read `now`
  from the server clock, and evaluate the effective state, not the stored state alone.
- WHEN a fence observes a definitive failure of R on a stored non-terminal or `completed` request THE SYSTEM
  SHALL persist `authority_lost`, delete question, draft and reply, append a `collab_events` row and commit
  before answering; the request SHALL never be revived.
- WHEN a snapshot is superseded or unshared THE SYSTEM SHALL mark every request pinned to it `authority_lost` in
  the same transaction (`snapshotEnded`).
- IF Start or StageReply carries a fence other than the current `claim_fence` or the claim lease has lapsed THEN
  THE SYSTEM SHALL answer `collab_stale_fence`.
- IF a call targets an effectively terminal request THEN THE SYSTEM SHALL answer `collab_request_closed`.
- IF Claim targets a live claimed/running request with another idempotency key THEN THE SYSTEM SHALL answer
  `collab_request_claimed`.
- WHILE a request is `running` and its lease lapses or its deadline passes THE SYSTEM SHALL report
  `outcome_unknown`, which is terminal and never retried automatically.
- WHILE a request is `pending` past its deadline THE SYSTEM SHALL report `unavailable` if never claimed and
  `expired` otherwise.
- THE SYSTEM SHALL set `recipient_listed_at` only after every read of an inbox call succeeded and SHALL never
  report the recipient as online or offline.

Replies
- WHEN the recipient stages a reply THE SYSTEM SHALL require outcome in {answered, insufficient_evidence},
  answered with 1..20 citations, text <= 32 KiB, screened content, and citations verified against the pinned
  SnapshotRef inside the fence; it SHALL return `decide_url = https://connect.mctl.ai/collab/replies/{creq_}`.
- WHEN the recipient approves on the trusted page THE SYSTEM SHALL re-run R, re-verify citations and compare the
  shown reply digest before moving to `completed`; no MCP tool and no REST route approves.
- WHEN the sender reads status of a `completed` request and R still holds in that fence THE SYSTEM SHALL return
  the reply with `attestation: "owner_approved_text"`, `content_is_untrusted_data: true` and the citations
  exactly as submitted.
- IF R fails definitively on the reply preview page THEN THE SYSTEM SHALL show neither question nor reply.

Limits, idempotency, hops
- IF a new ask would make `hop > 2` THEN THE SYSTEM SHALL answer `collab_hop_limit`; ask SHALL take sorted
  per-principal advisory locks for sender and recipient before the project lock.
- IF quotas are exceeded (3 open per sender/project, 20 open per project, 30 asks per sender/project per 24h, 3
  claimed|running per recipient/project) THEN THE SYSTEM SHALL answer `collab_limit_requests` (429).
- WHEN an ask, claim, stage reply or approve is repeated with the same key and digest THE SYSTEM SHALL return the
  stored record with `replayed: true`; a different digest SHALL be `collab_idempotency_conflict`.
- IF the fence cannot obtain its slot or row lock within 2 s / 1500 ms THEN THE SYSTEM SHALL answer `collab_busy`
  (503) for bounded calls; refuse, cancel and reject SHALL use the de-escalation class with no slot.

Content protection and audit
- THE SYSTEM SHALL check raw request bytes with `jcs.Canonicalize` before decoding on the ask and reply REST
  routes and SHALL screen question and reply with `secretscan.Scan` plus the collab profile, naming only the
  rule on refusal.
- THE SYSTEM SHALL write an `auditCollab` row for every M3 operation and page decision containing only
  principals, ids, version, revision, fence, state, counts, sizes and refusal code, and SHALL never write
  question, reply, snippet, path or title to audit, events, logs, spans, metrics or errors.
- WHEN 30 days have passed since a request ended or its deadline, or R fails definitively on a content-holding
  row, THE SYSTEM SHALL delete question, draft and reply via `PurgeRequestContent` in the hourly purge loop.

Flags
- WHILE `COLLAB_INBOX_ENABLED` is not exactly `"true"` or snapshots are not mounted THE SYSTEM SHALL create no
  `collab_requests` table, mount no inbox route, tool or page kind, and refuse `agent.question.ask`.

End-to-end
- WHEN two non-admin principals run the flow in both directions on two projects THE SYSTEM SHALL deliver the
  correlated reply, deny an unrelated third principal before delivery, deny cross-project access, and bind all
  citations to the authorized snapshot.

## Out of scope

- M2 snapshot staging/publication itself (mctl-api#1231); M3 consumes it only through `SnapshotGate`.
- Any recipient-side model inference, autonomous reply, push notification, MCP Events/Tasks
  (.github#405/#407), or fallback provider; native automation remains P1 and separately gated.
- Live pilot, deployment, flag activation, provider credential transfer or linking (M4 / .github#455).
- Changes to agents#891, gitops#2278, existing grants, WorkItems, intents, execution requests or #868 rights.
- Recall of already delivered content.

## Open questions

- The slice texts (M3-1..M3-6, M3-G) live in the first issue comment, which this run could not read; the slice
  mapping in tasks.md is inferred from the merge order and contract and must be reconciled with that comment.
- Manual human-authored replies are the only path this proposal covers; whether a provider-eligible recipient
  mode for fresh inference is ever in scope is deferred to M4 and must be labelled as transport-only proof here.
- `docs/collaboration.md` states that expiry and owner-role loss bump `authority_revision` (C0 says this is
  wrong); M3 relies on full re-evaluation of R, not on revision alone. The doc correction belongs to S0 slices.
