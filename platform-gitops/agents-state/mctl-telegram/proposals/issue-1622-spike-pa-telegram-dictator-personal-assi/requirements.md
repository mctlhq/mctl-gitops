# Telegram Dictator vs MCTL Personal Assistant: architecture gap analysis (research spike)

## Context

Issue #1622 asks for a research-only assessment of Telegram's official Dictator
(`TelegramMessenger/Dictator`), both as a reference implementation and as a
competitor of the MCTL Personal Assistant (PA, ADR 0011, epic #1312). Dictator
runs Hermes Agent (NousResearch) in an isolated Linux VM on a Mac, exposes it in
Telegram for macOS as a pinned "AI Assistant" chat, injects the model provider
key from a host-side proxy, and builds UI with Loom (add-ons, widgets). MCTL PA
is a cloud Bot API bot on the managed runtime that calls the user's MCTL MCP
servers through a connector executor, with approvals, taint, egress policy and a
hash-chained audit log.

The deliverable is a single pinned-evidence document in this repository
(`docs/spikes/telegram-dictator-gap-analysis.md`), modelled on the existing
`docs/spikes/assistant-builder-ui-reference.md`, plus drafted (not filed)
follow-up issues. It matters because Dictator is the first first-party,
local-first Telegram agent: it sets user expectations for PA and is evidence for
or against a local desktop execution path, while copying its design without
evidence could weaken the PA threat model
(`docs/agent-runtime/personal-assistant-threat-model.md`).

## User stories

- AS the PA owner I WANT a source-pinned trace of Dictator's execution path SO THAT
  I can judge which of its claims are code-backed before changing the PA roadmap.
- AS a PA security reviewer I WANT Dictator's controls mapped onto the PA threat
  model (T1-T14) SO THAT I can see where MCTL is stronger, weaker or not comparable.
- AS a roadmap planner I WANT a prioritized gap matrix linked to existing issues
  (#1312, #1028, #1048, #1320, #1395, #1398, #1506, #1589) SO THAT follow-ups do
  not duplicate open work.
- AS a maintainer I WANT a licensing and dependency verdict SO THAT nobody reuses
  Dictator code or Hermes without a clear legal basis.

## Acceptance criteria (EARS)

- WHEN the spike document is written THE SYSTEM SHALL record the pinned Dictator
  commit (`93f3e818f3b0a1e7406341e925f794285b462f79` at time of investigation, or a
  newer commit explicitly re-pinned with its date) and the mctl-telegram main SHA it
  read, and cite every claim as `path:line` at those SHAs.
- WHEN a claim about Dictator comes only from its README, docs or the marketing page
  (`macos-beta.telegram.org/dictator/`) THE SYSTEM SHALL label it `VENDOR-DOCUMENTED`,
  and only claims read in source SHALL be labelled `VERIFIED`; claims about code not
  present in the public repository (e.g. `packages/LocalAgent`, `packages/AIAssistantUI`,
  `packages/Loom` in the telegrammacos tree) SHALL be labelled `UNKNOWN`.
- THE SYSTEM SHALL include an architecture diagram and at least one sequence diagram
  for each of: Dictator voice/text turn with a Telegram write requiring confirmation,
  and MCTL PA interactive turn with an approval card.
- THE SYSTEM SHALL include a comparative matrix covering at least: input/voice,
  Telegram transport, agent runtime, model/provider proxy, credential custody,
  isolation, network egress, persistence/memory, reconnect, grants/revocation,
  host OS integration, UI surface, audit, emergency stop, multi-account isolation.
- THE SYSTEM SHALL include a threat-model section that, for each PA threat T1-T14,
  states whether Dictator provides code evidence, only a UI toggle/doc claim, or
  nothing observable.
- THE SYSTEM SHALL include a licensing section stating the licence status of the
  Dictator repository, its submodules (`third-party/agent-desktop`) and Hermes Agent,
  each with the file or URL it was read from.
- THE SYSTEM SHALL include a gap matrix where every row has: priority, existing
  issue mapping (or "new"), a concrete testable proposal, cost/complexity estimate,
  and one of adopt / experiment / defer / reject.
- THE SYSTEM SHALL give an explicit verdict on whether a separate local desktop execution spike is justified, with its reasons.
- THE SYSTEM SHALL include a Loom comparison matrix with the columns Loom, A2UI, AG-UI and MCP Apps and at least these rows: UI description model, executable code, interactivity and events, streaming updates, isolation and sandbox, persistence, cross-platform reach, licensing. Every cell carries an evidence label (`VERIFIED`, `VENDOR-DOCUMENTED`, `UNKNOWN`) with its source, and the section builds on the earlier MCTL A2UI and MCP Apps research rather than restarting it.
- WHEN the report classifies Loom, LoomWidgets or LoomCompilerXPC as unavailable THE SYSTEM SHALL first have searched the public Telegram macOS repository (and recorded the repository, commit and date read); only a search that found nothing at a pinned commit supports `not public`, and an unreachable repository is `UNKNOWN`.
- WHEN the report compares the Dictator local agent runtime with MCTL THE SYSTEM SHALL compare it not only with PA and the Local Bridge but with the existing MCTL directions for agent security, harness engineering, agent session lifecycle management, execution isolation with a credential proxy, and the multi-provider AI gateway; it SHALL name each existing epic or issue it found (verified with `gh issue view`, otherwise `UNKNOWN`) and map every gap to one of them or to "new" with a reason.
- WHILE performing the research THE SYSTEM SHALL NOT install or run Dictator, copy
  Dictator source into this repository, access production, change code, schemas,
  flags or deployments.
- IF a primary source is unreachable or a linked MCTL issue cannot be read THEN THE
  SYSTEM SHALL record the gap as `UNKNOWN` and never infer absence from it.
- WHEN follow-up work is proposed THE SYSTEM SHALL draft at most four follow-up issues inside the document (title, goal, acceptance), only for gaps that no existing issue or epic from the comparison above already covers, and SHALL NOT file them without owner GO.
- WHEN the final research report is ready THE SYSTEM SHALL record, in its header, the versions and read dates of every source, the access limitations hit, and the hypotheses that remain unverified; and SHALL have it independently reviewed (a reviewer other than the author) against an exact commit SHA of the PR head, recording that SHA in the PR. A review of an earlier head is not a review of the final one.

## Out of scope

- Installing, building or running Dictator, Hermes or agent-desktop.
- Copying or vendoring any Dictator code, prompts or assets.
- Any change to PA code (`internal/pa/...`), ADR 0011, the threat model, the Local
  Bridge (`internal/bridge`, `cmd/local`), deployment or feature flags.
- A new UI renderer; Loom adoption; A2UI/AG-UI/MCP Apps changes beyond comparison.
- Merging the research PR: the author opens it and it passes the review gates; the owner merges.
- Filing the follow-up issues (drafts only).

## Open questions

- The Telegram transport (`packages/LocalAgent`) and UI (`packages/AIAssistantUI`)
  live in the Telegram for macOS tree, not in the Dictator repository. Whether the
  telegrammacos source at a matching commit is public and should be pinned too is
  unresolved; until then those components are `UNKNOWN`.
- The Dictator repository has no root `LICENSE` file at the pinned commit (only
  `App/Licenses/hex-LICENSE` and the Apache-2.0 `agent-desktop` submodule). Whether
  Telegram intends a licence (and therefore whether any reuse is ever possible) is
  unknown; the proposal assumes "all rights reserved, reference only".
- #1312 (PA epic) is closed; the spike assumes the PA roadmap now continues through
  the open phase issues (#1320 etc.) and maps gaps there.
- Hermes Agent's own licence and its compatibility with MCTL's managed runtime need
  to be read from the upstream repo at a pinned tag; not done in this investigation.
