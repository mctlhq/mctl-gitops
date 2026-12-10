# Design: issue-1630-spike-compliance-telegram-api-and-ai-dat

## Current state

Pinned revision: `mctlhq/mctl-telegram@2761b00af5ea3b2d30c99c83fc4c15c7964e6238`
(committed 2026-12-02). The preview deploys the same commit (`main-2761b00`).
Production runs release `0.160.0`.

### Telegram-derived data flows found in the clone

- **Hosted MTProto reads.** `internal/telegram/` (messages, `search.go`,
  `media_download.go`, `dialogs.go`, `read_history.go`) is exposed as MCP tools
  wired in `internal/mcp/tools.go` / `server.go`. Read tools include
  `list_dialogs`, `list_folders`, `list_topics`, `get_messages`,
  `get_unread_messages`, `search_messages`, `get_media`, `prepare_get_media`
  and `mark_read`. Results go to whichever MCP host the user connected
  (allowed origins and client profiles below).
- **Broadcast-content kill switch.** `internal/telegram/broadcast_content.go`
  (`BroadcastContent`, `refuseBroadcastPeer`, `ErrBroadcastContent`) is backed
  by `internal/config/config.go` `broadcastContentFromEnv`. That function reads
  unset or empty `BROADCAST_CONTENT_ENABLED` as ON, and any unrecognised value
  as OFF. With the switch off, a scoped search of a broadcast channel is refused,
  and `searchGlobalWith` drops broadcast hits (`decodeGlobalSearchMessages(...,
  dropBroadcast)`). With the switch on, global search returns broadcast hits,
  and per `search.go` comments "no sponsored messages are fetched either way".
- **Sponsored messages (#851/#906).** `internal/telegram/sponsored.go`
  `fetchSponsored` calls `messages.getSponsoredMessages` and keeps
  `shown/posts_between` items, labelled Sponsored or Recommended.
  `ReportSponsoredViews` calls `messages.viewSponsoredMessage`.
  `internal/telegram/sponsored_views.go` de-duplicates reports per user for
  `SponsoredViewTTL` (5 min) in process memory. `internal/mcp/sponsored.go`
  attaches the items to the result (`attachSponsored`) and asks the model in
  `sponsoredToolGuidance` to show them verbatim. `reportSponsoredViews` then
  reports a view as soon as the tool result is non-error, i.e. when the
  items were *returned to the MCP caller*. The Local Bridge mirrors this in
  `cmd/local/daemon.go` (`wrapSponsored`, `addSponsored`, `reportSponsoredViews`,
  with its own `sponsoredViews` set). The search grep found no click reporting
  (`messages.clickSponsoredMessage`).
- **Hidden chats (#1152).** `internal/mcp/hidden.go` `hiddenScopeGuard` fails
  closed when the hidden set cannot be read, refuses hidden peers, and filters
  dialogs, messages, search matches and sponsored entries on the way out.
  This covers Local Bridge accounts too.
- **Protected content.** `internal/telegram/media_download.go` refuses media
  of a message with `Noforwards`. `internal/mcp/bulk_media.go` handles the
  same case. A grep for `Noforwards`, `TTLPeriod` and self-destruct markers
  found no hits in `internal/telegram/messages.go`, so text of protected or
  self-destructing messages may reach the model. This must be confirmed in
  the audit (task 3).
- **Read state.** `mark_read` uses `read_history.go`
  (`channels.readHistory` / `messages.readHistory`). Whether any read tool
  marks messages read as a side effect is to be confirmed.
- **Communication agent (autonomous monitoring).** `internal/agent/listener/`
  (`listener.go`, `history.go`, `extract.go`, `attachment.go`) subscribes to
  MTProto updates per `agent_profile` and queues jobs (`internal/agent/queue`).
  `internal/agent/policy/policy.go` and `executor/` gate replies, including
  owner_profile disclosure matching (`internal/agent/profile/disclosure.go`).
  Third-party message content is retained `AGENT_RETENTION_DAYS` (default 30)
  and leads are kept `AGENT_LEAD_RETENTION_DAYS` (default 90), per `config.go`.
- **Personal Assistant.** `internal/pa/` and `internal/paserver`. Owner consent
  is `internal/pa/convo/consent.go` (`ConsentVersion` pa-data-flow/v1, 24 h
  conversation retention, `/forget`, `/consent withdraw`) plus a separate
  action consent for writes. The consent text covers the account owner only.
  Third parties whose messages enter PA context have not consented.
- **External model hosts.** The PA worker (`cmd`/`internal/agentworker`) calls
  an OpenAI-compatible endpoint. Deployed (see below), that is Anthropic
  Claude Sonnet 5.5 through the Cloudflare AI Gateway.
- **Events, notifications and scheduled jobs.** `internal/events` (Valkey relay),
  `internal/notify/classify.go`, `internal/digest` (operator digest of sign-ins,
  not message content), `internal/sweeper` (retention).
- **MCP Apps / UI.** `internal/mcpui`, `internal/dashboard`, the `telegram_dashboard` tool.
- **Logs.** `internal/audit/redact.go` slog redaction. Sponsored text is never
  logged (`fetchSponsored` comment); peers are logged via `RedactPeer`.
- **Public disclosures.** `internal/web/privacy.html` lines 54-59 say there is
  no training by the service, tell the user to turn off training in their AI
  client, and state that sponsored messages "are returned ... and tells Telegram
  they were shown". Copy changes belong to #852.

### Deployed state checked:

- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram/values.yaml`: image tag
  `0.160.0`; `MCP_APPS_ENABLED: "true"` with `MCP_APPS_WORKSPACE_ONLY: "true"`;
  `ALLOWED_ORIGINS` includes chatgpt.com, chat.openai.com, claude.ai,
  antigravity.google, gemini.google.com and grok.com; `MCP_CLIENT_PROFILES`
  names third-party clients (`pa-prod`, town.com core-reply, agentspodium
  core-readonly, Antigravity, Claude, ChatGPT, VS Code, the mctl Cloudflare MCP
  portal); `AGENT_ENABLED: "true"`, `AGENT_KILL_SWITCH: "false"`;
  `PA_ENABLED: "true"`; `BROADCAST_OPERATORS` set. `BROADCAST_CONTENT_ENABLED`
  is NOT in the plain env. Several `envFrom` secretRefs exist (lines 568-586)
  and could not be read, so the effective value is UNKNOWN (code default: ON).
- `$MCTL_GITOPS_ROOT/services/labs/agent-worker-pa/values.yaml`:
  `AGENT_MODEL: "anthropic/claude-sonnet-5-5"` via
  `AGENT_OPENAI_BASE_URL` = Cloudflare AI Gateway `.../mctl-telegram/compat`;
  `AGENT_PA_STREAMING: "true"`; tag `0.160.0`. The gateway's logging and
  retention settings are not in gitops: UNKNOWN.
- `$MCTL_GITOPS_ROOT/services/labs/pa-server/values.yaml`: `PA_ENABLED`,
  `PA_EXTERNAL_TOOLS_ENABLED`, `PA_WRITES_ENABLED`, `PA_SERVER_TG_ENABLED` all
  `"true"`; external MCP `alice.mctl.ai` (`PA_SERVER_ALICE_*`); Mini App
  `PA_APP_URL https://tg.mctl.ai/pa/link/app`; bot `mctl_pa_bot`.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-telegram-preview/values.yaml`: tag
  `main-2761b00` (= pinned SHA); `AGENT_ENABLED`, `PA_ENABLED`,
  `PA_STREAMING_ENABLED` `"true"`.
- mctl MCP tools: not called in this run. Live service status, logs and Secret
  contents were not observed, and nothing here treats them as absent.

### Preliminary findings (candidates for the owner-decision list, to be verified)

1. **View reported on return, not on display.** `reportSponsoredViews`
   (hosted and Local Bridge) reports `viewSponsoredMessage` once a tool result
   carrying the items is returned. Display depends on the model obeying
   `sponsoredToolGuidance`, and the server cannot observe it.
   `privacy.html` line 59 publicly states the views are reported.
2. **Broadcast content likely ON by default.** The flag is unset in plain env
   and the code defaults it ON, so production probably hands channel posts to
   third-party AI hosts.
3. **Global search returns broadcast hits without sponsored messages** while
   the switch is on (`search.go`).
4. **Protected/self-destructing text** has no observed guard in text reads.
5. **Third-party consent gap.** PA consent and the privacy copy cover the
   account owner. The communication agent monitors and stores third-party
   messages (30/90-day retention). The content-licensing AI terms ask for
   context-specific consent from all relevant users.

## Proposed solution

This proposal delivers a research package, not code. Every artifact is a Markdown
file committed to the repo under `docs/compliance/telegram-ai-audit/` (a new
directory beside the existing `docs/reports/` and `docs/spikes/`), in one
docs-only PR:

1. `README.md`: scope, pinned SHAs (repo and gitops), policy source list with
   retrieval date 2026-12-03 and clause ids (API terms §§1.1-1.5, 2.1-2.4,
   3.1-3.3, 4; content-licensing legitimate-client exception and AI
   restrictions; sponsored-messages display/view rules; Bot API, Mini App and
   Bot Developer terms for `mctl_pa_bot` and the PA Mini App), and a disclaimer
   that this is not legal advice.
2. `inventory.md`: the data-flow table from "Current state", with columns
   flow / code path / trigger / recipients / retention / evidence status
   (OBSERVED, DEFAULTED-FROM-CODE, UNKNOWN).
3. `matrix.md`: rows are the 5 sources (private chat, group, broadcast channel,
   News Added, For You) and columns are the 7 uses. Each cell records purpose,
   actors, recipients, authorization basis, consent and revocation path,
   minimization, existing gate, verdict (GO / CONDITIONAL / HOLD / NO-GO),
   and evidence ids. Training is NO-GO across the board, consistent with
   `privacy.html`. For autonomous monitoring and indexing of third-party content,
   the expected default is HOLD until there is written clarification or a consent
   mechanism.
4. `sponsorship-audit.md`: a side-by-side of hosted and Local Bridge for fetch,
   cache (none beyond the 5-minute view set), label, display, click and view
   report, plus global search and hidden-chat filtering. It is built from code
   reading and existing unit tests (`internal/telegram/sponsored_views_test.go`)
   only, with no live calls.
5. `controls.md`: proposed fail-closed controls with rollout order and
   compatibility impact. Candidates:
   - (a) make `BROADCAST_CONTENT_ENABLED` default OFF, or require an explicit value;
   - (b) report views only after a host-side display signal (for example an MCP
     Apps render acknowledgement), and otherwise do not return channel posts;
   - (c) guard `Noforwards` and TTL text in reads;
   - (d) add an explicit third-party content notice and consent scope for agent
     and PA monitoring;
   - (e) treat unknown peer types, unknown policy states and unreadable config
     as refuse.

   Each control names the file it would touch, e.g. `config.go`
   `broadcastContentFromEnv` or `mcp/sponsored.go` `reportSponsoredViews`.
6. `owner-decisions.md`: the urgent findings, each with evidence, the risk if
   left, the fail-closed option and its compatibility cost. No changes are applied.
7. `telegram-clarification-draft.md`: a short draft covering inference-only and
   user-directed processing, AI-free rendering, consent for third-party content,
   MCP host data paths and sponsorship obligations. It lists contact-route
   candidates for the owner to pick and is marked NOT SENT. Wording is
   coordinated with #852.
8. `backlog.md`: remediation items mapped to #852, #851, #906, #1152, #1621 or
   "new issue proposed". Each item has a testable gate, e.g. a unit test asserting
   `broadcastContentFromEnv()` is false when unset, or a test asserting that no
   `viewSponsoredMessage` call happens without a display acknowledgement. It also
   states a policy review cadence (quarterly, plus on any change to the three
   Telegram policy URLs) and the dependency edge "News Feed follow-ups require
   matrix rows News Added / For You at CONDITIONAL or better".
9. `review.md`: the exact report commit SHA to review, and a slot for the
   independent reviewer's sign-off.

The research is done with read-only means: code reading, `git grep`, existing
tests run offline (`go test ./internal/telegram/ -run Sponsored`), and gitops
reading. There are no MTProto calls and no real data.

## Alternatives

- **Fold the audit into #852.** Dropped: #852 owns disclosure copy, and the
  issue explicitly separates the evidence and policy package from it.
  Merging them would couple copy edits to an unfinished legal reading.
- **Fix the obvious findings in the same PR** (flip the broadcast default,
  defer view reporting). Dropped: the issue forbids behaviour changes without
  owner GO and independent review. Both fixes also have compatibility impact
  (channel reads stop, so do ad reports) that needs an owner decision.
- **Keep the package outside the repo** (in a private doc or gitops
  agents-state only). Dropped: the evidence cites code at a SHA, and reviewers
  need it next to the code. Nothing in it is secret. Anything sensitive, such as
  operator ids, is referenced by config key, not value.

## Platform impact

- Migrations: none. The change is docs only and creates no runtime or deployment change.
- Backward compatibility: no behaviour change. The proposed controls in
  `controls.md` list their own compatibility cost for a later owner decision.
- Resources: none.
- Risks and mitigations:
  - *Over-asserting deployed config.* Every value carries an evidence status.
    UNKNOWN is never rendered as "off".
  - *Report read as legal clearance.* Every artifact carries a header saying it
    is contractual interpretation, not legal advice, and that filing does not
    authorize execution.
  - *Leaking private data in a public repo.* No production content, user
    ids or Secret values. Config keys only. Synthetic personas (Alice, Bob)
    only, per CLAUDE.md.
  - *Draft accidentally sent.* The draft is marked NOT SENT, and sending is
    explicitly out of scope.
  - *Report goes stale.* The SHA is pinned, and the review cadence is defined in `backlog.md`.
