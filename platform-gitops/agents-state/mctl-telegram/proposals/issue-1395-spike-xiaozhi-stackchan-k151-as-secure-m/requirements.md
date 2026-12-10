# Spike revision 3: XiaoZhi / StackChan K151 as a secure MCTL Desk Agent voice client, with Option D (Native Cloud MCP Bridge) — research only

## Context

Issue mctlhq/mctl-telegram#1395 asks for a research-only spike: can XiaoZhi-compatible ESP32 devices, starting with the M5Stack StackChan K151, become a secure voice surface for the MCTL ecosystem without implementing or deploying a device gateway prematurely? Revision 1 (2026-11-22, the proposal on mctl-gitops `main`, last commit `cb0eff17`, `.status.yaml` = `proposed`) and revision 2 (mctl-gitops PR #2938, head `f86d3b96`, closed unmerged 2026-12-06) compared options A, B and C. They recommended `GO_FOR_HARNESS_ONLY` for the separately owner-limited B1 harness (#1409, draft PR #1410, closed, branch `spike/xiaozhi-protocol-sim-1409` retained at `7269b8f`). They also kept three P1 real-device blockers on hard DEFER: G-ID (device identity), G-DISC (spoken disclosure) and G-ADR (PA principal and consent model). The 2026-11-23 addendum added a voice-UX comparison: Telegram voice message versus physical device.

The 2026-12-08 owner amendment (GO_RESEARCH WITH AMENDMENTS) authorizes a fresh research-only pass that adds **Option D, the Native Cloud MCP Bridge**:

    stock device -> XiaoZhi vendor cloud (ASR/LLM/TTS) -> vendor-issued outbound WSS "MCP access point" <- thin bridge -> approved Streamable HTTP MCP server

The owner has a physical StackChan/CoreS3. Its XiaoZhi console shows a vendor WSS MCP access point with status Offline. The exact firmware version and live interoperability are NOT_VERIFIED. This revision supersedes revisions 1 and 2 as the proposed artifact set, keeps every earlier gate, and returns one decision from `REUSE_THIN_BRIDGE` / `SELF_HOSTED` / `DEFER` / `NO_GO`. It implements nothing, deploys nothing, uses no credential, touches no device and spends nothing beyond this investigator run.

**Recommendation (detailed in design.md, "Decision package"):** `REUSE_THIN_BRIDGE`, conditional and research-scoped. Option D is the cheapest credible path to a first safe voice task, but only for **anonymous, public, read-only** MCP servers; Portfolio's `https://dmitriimashkov.com/mcp` is the first candidate. It is authorized here **only** as D0 (evidence ledger, this document set) and as the *design* of D1 (a synthetic, loopback-only reverse-bridge fixture). D1 implementation and every live step, D2 through D5, need separate explicit owner approval. Everything that touches the Personal Assistant (PA) or private data stays `DEFER` under G-ID, G-DISC and G-ADR. Option D never grants a device or the vendor cloud any PA authority.

## User stories

- AS the platform owner I WANT a source-pinned evidence ledger that separates protocol-documented, implementation-observed, vendor-documented, owner-observed and hardware-verified claims SO THAT I can approve or refuse each later step on facts, not assumptions.
- AS the platform owner I WANT options A, B, C and D compared with Telegram-voice-first and defer on one matrix SO THAT I choose the cheapest safe next experiment instead of the most interesting one.
- AS the security owner I WANT a threat-model delta for the vendor-cloud reverse bridge, kept separate from the PA trust model (ADR 0011, I2) and from B1 (#1409), SO THAT no device, vendor account or bearer URL ever inherits Telegram or PA authority.
- AS a future D1 implementer (only after a separate GO) I WANT an exact, credential-free fixture specification (fake vendor MCP client, fake Streamable HTTP MCP upstream, one synthetic public read-only tool) SO THAT "protocol compatible" can be shown without a device, a vendor account or a network.
- AS the owner deciding on D2 I WANT a pre-flight checklist (rotated access-point credential, vendor data-flow disclosure, public-only tool pin, kill switch, measurements) SO THAT a hardware pilot, if approved, is bounded and reversible.
- AS a coordinator of mctlhq/.github#436 (Universal Local Bridge) and #451 (MCP Platform epic) I WANT D5 to state how a vendor reverse bridge would relate to those efforts SO THAT this spike does not create a duplicate runtime.

## Acceptance criteria (EARS)

### Evidence and source ledger (D0)

- WHEN the proposal cites an upstream fact THE SYSTEM SHALL pin it to a repository, a 40-hex commit and a file path (and lines where meaningful), and classify it as one of `PROTOCOL_DOCUMENTED`, `IMPLEMENTATION_OBSERVED`, `IMPLEMENTATION_INFERRED`, `VENDOR_DOCUMENTED`, `OWNER_OBSERVED`, `HARDWARE_VERIFIED` or `NOT_VERIFIED`.
- WHEN a claim has been checked only in a simulator THE SYSTEM SHALL label it `protocol_compatible_sim` and never `HARDWARE_VERIFIED` or "user-acceptable latency".
- THE SYSTEM SHALL record the license of every upstream that a later step would copy, fork or run (`78/xiaozhi-esp32`, `m5stack/StackChan`, `m5stack/StackChan-BSP`, `xinnan-tech/xiaozhi-esp32-server`, `78/mcp-calculator`, `StanleyChanH/MCP2Xiaozhi`). It SHALL mark a repository with no detected license as "no reuse permitted until the license is clarified".
- THE SYSTEM SHALL state, for Option D, which parts of the vendor access-point protocol are documented and which are only inferred from the vendor sample `mcp_pipe.py`: transport, initialization, discovery and pagination, call and error shape, authentication, reconnect and limits.
- THE SYSTEM SHALL keep three things distinct in every section: (a) device-side MCP, where the ESP32 is an MCP server controlled by its backend; (b) cloud-side reverse tool publishing (Option D), where the vendor cloud is an MCP client of a bridge; (c) an MCTL self-hosted speech gateway (A/B).

### Decision and option matrix

- THE SYSTEM SHALL compare A, B, C, D, Telegram-voice-first and DEFER on security, maintenance, licensing, fork surface, latency, running cost, ASR/LLM/TTS locality, Russian-first multilingual support, interruption, privacy and vendor data flow, fleet management, PA compatibility and Edge Independence.
- THE SYSTEM SHALL produce exactly one decision from `REUSE_THIN_BRIDGE` / `SELF_HOSTED` / `DEFER` / `NO_GO`, with the blocking P1/P2/P3 evidence for every refused or deferred scope.
- THE SYSTEM SHALL preserve the B1/B2/B3 split (#1409, #1411, #1412), the A/B/C analysis and the PA Phase 1–4 holds of ADR 0011 unchanged.

### Identity, authority and data-flow invariants

- WHILE any D-scope work is in progress THE SYSTEM SHALL NOT give the device, the vendor cloud, the vendor account, the access-point URL or the bridge any PA principal, Telegram identity, OAuth token, `pa-data-flow/v1` consent or personal MCP scope.
- IF a proposed D-scope MCP upstream requires user authentication or exposes private, personal or write tools THEN THE SYSTEM SHALL classify it out of scope for D1 and D2 and route it to G-ADR / #1412.
- THE SYSTEM SHALL treat the vendor access-point URL and any token it embeds as a bearer secret. It SHALL require that the endpoint exposed in the issue be rotated before any live test, never be committed, logged or pasted into an issue, and live only in an owner-controlled secret store.
- THE SYSTEM SHALL require that a bridge expose only tools from a committed pin (name, input-schema hash, description hash, annotations), modelled on `internal/pa/catalog/pin.json`. Tools, descriptions or schemas that differ from the pin SHALL be denied. The bridge SHALL forward only the JSON-RPC methods `initialize`, `notifications/initialized`, `ping`, `tools/list` and `tools/call`.
- IF the vendor cloud requests a non-pinned tool, a non-allowlisted method, a payload over the size cap or a malformed frame THEN THE SYSTEM SHALL return a JSON-RPC error without contacting the upstream.
- THE SYSTEM SHALL state the vendor data flow explicitly: every utterance, its transcript, the tool arguments and the tool results reach the vendor cloud and its model providers. D2 SHALL therefore be limited to content that is already public.
- WHILE Option D is in any phase THE SYSTEM SHALL keep Edge Independence: no MCTL service, health check, deploy gate or alert may depend on the vendor cloud or on the bridge being connected.

### Simulator (D1 design only)

- THE SYSTEM SHALL specify a loopback-only D1 fixture made of a fake vendor MCP client over WebSocket, the thin bridge, and a fake Streamable HTTP MCP upstream with one synthetic read-only tool. Its fixtures, assertions, commands and evidence format SHALL need no network, credentials or real identities.
- THE SYSTEM SHALL keep D1 separate from B1 (#1409): its own directory, its own CI job and its own threat model. The PR #1410 harness SHALL NOT be extended in place.
- THE SYSTEM SHALL specify D1 cases for initialize, discovery with `nextCursor` pagination, a call that succeeds, an upstream error, an unknown tool, a malformed frame, an oversized frame, a replayed or duplicated id, upstream timeout, a vendor-side disconnect with bounded reconnect, revoke-during-call (fencing) and the kill switch.

### Product validation (D4, proposed targets only)

- THE SYSTEM SHALL propose, without fabricating results: first successful safe task; discovery success rate; call success rate; wake/ASR-to-first-audio and end-to-end task latency p50/p95; reconnect recovery time; false activation and misdelivery; consent understanding; incremental cost per 100 turns. Every value SHALL be labelled a hypothesis until measured.
- THE SYSTEM SHALL define go/no-go thresholds for D2 to D3, for purchasing more hardware and for productizing.

### Governance

- THE SYSTEM SHALL NOT authorize implementation, deployment, a device, credential use, a merge, the Tier 2 implementer or the old #1395 Temporal approve path. Each of D1 to D5 SHALL list its own approval barrier.
- IF retained artifacts (PR #1410 branch, PR #2938 branch, the proposal on gitops `main`) are referenced THEN THE SYSTEM SHALL cite them read-only and SHALL NOT reopen, merge or overwrite them outside the orchestrator's own proposal write.

## Out of scope

- Any live call to the vendor access point, any use of the owner's device or vendor account, and any credential, rotated or not.
- Firmware flashing, OTA, hardware purchase, procurement commitment.
- Deploying a bridge, gateway, Worker or service; creating a repository or service; changing gitops.
- PA integration, PA identity changes, ADR 0011 amendments, `pa-data-flow/v1` changes, PA Phase 2 activation.
- Telegram private content, personal MCP scopes, mctl-academy authenticated tools, write tools, Alice actions, spoken disclosure of private chats.
- Implementing the Telegram-voice-first path (it is compared, not built).
- Replacing #436 / #451 platform coordination or building a multitenant transport.
- Owner GO for anything beyond accepting this research package.

## Open questions

- **Vendor access-point protocol.** The official firmware docs at `78/xiaozhi-esp32@aef367f` describe device-side MCP only. The cloud access point is evidenced only by the console the owner saw and by the sample `78/mcp-calculator@c537f71` (`mcp_pipe.py`: a full `MCP_ENDPOINT` URI, no auth header, newline-delimited JSON-RPC text frames). Which MCP protocol version the vendor client negotiates, whether it follows `nextCursor`, how it handles `tools/list_changed`, its per-call timeout and its tool-count or size limits are NOT_VERIFIED. D1 assumes standard MCP 2025-era JSON-RPC and records each assumption as a fixture parameter.
- **Credential form.** Is the access-point credential embedded in the URL query (as the sample implies), can it be rotated in the console, and does rotation drop live connections? NOT_VERIFIED. The exposed one must be treated as compromised.
- **Vendor terms and data residency.** The xiaozhi.me terms of service, retention, model providers and jurisdiction were not read in this run (no live web fetch of vendor terms). This blocks D2 (gate G-D-VENDOR).
- **Licenses.** `78/mcp-calculator` and `m5stack/StackChan` report no SPDX license through the GitHub API. Is any reuse permitted? Until clarified, D1 writes its own bridge and does not copy `mcp_pipe.py`.
- **Russian-first.** Vendor-cloud ASR/TTS quality for Russian on the owner's account is NOT_VERIFIED.
- **Academy (D3).** labs/mctl-academy runs with `ACADEMY_MCP_AUTH: "on"`. Whether a public, unauthenticated catalog subset exists is unknown. D3 stays optional and blocked until it is confirmed.
- **Bridge host.** "No new repo/service by default" leaves an owner-run process on an owner host (like the ADR 0006 daemon pattern) as the default for D2. Whether a managed transport belongs to #451 is a D5 question.
- **Interpretation.** The issue's decision vocabulary (`REUSE_THIN_BRIDGE` / `SELF_HOSTED` / `DEFER` / `NO_GO`) is read as applying to Option D's next step. The PA-integrated device remains `DEFER` regardless.
