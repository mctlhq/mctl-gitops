# Tasks: issue-1630-spike-compliance-telegram-api-and-ai-dat

All tasks are documentation and read-only analysis under
`docs/compliance/telegram-ai-audit/`. No code, flag, deployment, live RPC or
external correspondence.

- [ ] 1. Pin sources: record the repo SHA, the mctl-gitops commit of the four `services/labs/*/values.yaml` files, and the retrieval date and clause ids of the three Telegram policy URLs plus the Bot/Mini App terms. Write `README.md` with the not-legal-advice header. — DoD: every SHA and clause id is present, and the sources list matches the issue.
- [ ] 2. Data-flow inventory (depends on 1): one row per flow listed in design.md "Current state" (hosted reads, Local Bridge `cmd/local/daemon.go`, search, media, agent listener, PA and worker, MCP Apps, events/notify/digest, sweeper retention, logs/redaction, external model gateway). Each row gives code path, trigger, recipients, retention and evidence status. — DoD: `inventory.md` has no flow without a file:symbol, and every gitops-unreadable value (e.g. `BROADCAST_CONTENT_ENABLED` behind `envFrom`) is marked UNKNOWN.
- [ ] 3. Control audit (depends on 2): broadcast kill switch (`broadcast_content.go`, `config.go` `broadcastContentFromEnv`, `search.go`), protected/self-destructing content (`media_download.go` `Noforwards`; confirm whether text reads in `messages.go` ignore it), hidden chats (`internal/mcp/hidden.go`), user-action consent (`set_send_consent`, `internal/pa/convo/consent.go`), read state (`read_history.go`, side effects of read tools). — DoD: each control has a verdict (present / partial / absent / unknown) backed by file:line evidence.
- [ ] 4. Sponsorship audit (depends on 2): compare hosted (`internal/mcp/sponsored.go`, `internal/telegram/sponsored*.go`) and Local Bridge (`cmd/local/daemon.go`) on fetch, cache, label, display, click, view report and dedup, plus global search and hidden filtering. — DoD: `sponsorship-audit.md` explicitly states whether a view is reported on return or on display, and whether click reporting exists, and cites the code for each.
- [ ] 5. Policy matrix (depends on 3, 4): 5 sources x 7 uses, each cell with purpose, actors, recipients, authorization, consent and revocation, minimization, gate, verdict and evidence ids. News Added / For You are evaluated as proposed (#1621). — DoD: `matrix.md` has all 35 cells with exactly one verdict each, training is NO-GO, and no cell relies on owner consent alone for third-party content.
- [ ] 6. Controls and owner decisions (depends on 5): `controls.md` with fail-closed proposals, rollout order and compatibility impact; `owner-decisions.md` listing the urgent findings (at least the preliminary five in design.md, confirmed or withdrawn). — DoD: each item names the file and symbol it would change, and no change is applied.
- [ ] 7. Clarification draft (depends on 5): `telegram-clarification-draft.md` covering inference-only and user-directed processing, AI-free rendering, third-party consent, MCP host data paths and sponsorship, with contact-route candidates and coordination notes with #852. — DoD: marked "NOT SENT, requires owner authorization", under 600 words.
- [ ] 8. Backlog and governance (depends on 6, 7): `backlog.md` mapping items to #852, #851, #906, #1152, #1621 or "new issue proposed", each with a testable gate; policy review cadence; News Feed dependency edge. `review.md` with the report SHA. — DoD: every owner-decision item has a backlog entry, and the review SHA is filled in after the final commit.
- [ ] 9. Open one docs-only PR (depends on 8), merge-commit strategy per CLAUDE.md. — DoD: the diff touches only `docs/compliance/telegram-ai-audit/`, and the PR body links #1630, #852 and #1621.

## Tests

- [ ] T1. `git diff --name-only origin/main` lists only files under `docs/compliance/telegram-ai-audit/`.
- [ ] T2. Every file:symbol citation resolves at the pinned SHA. This is checked with a script that greps each cited symbol in its cited file.
- [ ] T3. `go test -run 'Sponsored|Broadcast' ./internal/telegram/ ./internal/mcp/ ./internal/config/ ./cmd/local/` passes offline. These existing tests back claims in tasks 3-4, and no live RPC is involved.
- [ ] T4. A grep over the new docs for numeric Telegram ids, phone numbers, tokens and `secret/data/` values returns nothing beyond config key names.
- [ ] T5. `matrix.md` contains 35 verdict cells, and each verdict is one of GO, CONDITIONAL, HOLD or NO-GO.
- [ ] T6. `go vet ./...` and the existing docs tests in `docs/*_test.go` still pass, since the change is docs only.

## Rollback

Revert the docs-only PR (`git revert -m 1 <merge-sha>`). No runtime, configuration
or data state is touched, so nothing else needs undoing. If the clarification
draft was ever forwarded by the owner, that is outside this rollback and is
recorded in `review.md`.
