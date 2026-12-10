# Design: issue-1395-spike-xiaozhi-stackchan-k151-as-secure-m

Revision 3, 2026-12-08. Research only: this document authorizes no code, deployment, device access, credential use or spending. It supersedes revision 1 (gitops `main`, commit `cb0eff17`) and revision 2 (mctl-gitops PR #2938, head `f86d3b96`, closed) as the proposed artifact set, and keeps all of their gates.

## Current state

### mctl-telegram at `6a2924650809110b20c63bdbb91ca01afcce2cd1`

- **PA identity is Telegram-only.** `docs/agent-runtime/personal-assistant-threat-model.md` invariant I2: the principal is the Telegram user id from a filtered Bot API update, a verified `callback_query` or verified Mini App `initData`, "never taken from tool arguments, model output, a worker request field, a URL parameter or a browser cookie". The code follows it: `internal/pa/ingress.go` `Filter` returns a `VerifiedUpdate` whose `Principal{telegramID}` is the only principal type, and `internal/pa/linking/initdata.go` verifies `initData`. No device principal exists, so a device cannot be a PA principal without an I2 amendment (G-ADR, #1412).
- **PA ingress has no voice path.** `internal/pa/ingress.go` `messageFragments` reads only `text`, `caption` and photos (`photoFragment`); other kinds are dropped (`DropUnsupportedKind = "unsupported_kind"`). The Telegram-voice-first option therefore needs new ingress, transcription and a T13 consent change. It is not free.
- **The catalog pin pattern exists.** `internal/pa/catalog/pin.go` and `pin.json` / `pin_phase2.json` pin tool name, schema hash, description hash and tier. ADR 0011 says "A new, renamed or changed tool is denied until a reviewed PR updates the pin. A failed `tools/list` is an error, never an empty set." Option D's bridge allowlist reuses this *pattern* (not the code: the PA pin is bound to PA connections).
- **The egress pattern exists.** `internal/pa/egress/egress.go` implements ADR 0011's rules: HTTPS only, per-server host allowlist, DNS-pinned dial, private ranges denied, no redirects. A bridge upstream call needs the same rules.
- **Disclosure class.** Threat model T6: speaking text in a room is a `disclosure` action that always needs a card and is never lowerable. In Option D the device *always* speaks tool results aloud, so only content that is already public may reach a D tool.
- **Consent.** T13 `pa-data-flow/v1` names exactly one provider path (Nebius through Cloudflare AI Gateway) and says any new recipient breaks v1. The XiaoZhi vendor cloud would be a new recipient, so D cannot carry PA data under v1.
- **Local Bridge (ADR 0006, `internal/bridge`, `cmd/local`).** This is an outbound WebSocket from the user's machine to MCTL (`GET /bridge`). It uses a custom envelope (`internal/bridge/protocol.go` `Envelope`, `EncodeCall`, `EncodeResponse`, `EncodeError`), `aud=bridge` tokens (`internal/bridge/tokenhandler.go`) and an Ed25519 device key with proof of possession (`cmd/local/activate.go` `signDevicePoP`, `obtainDeviceCredentialViaPoP`). It is a precedent for "outbound socket, short-lived credential, device key". It is **not** reusable for D: the direction of trust is inverted (in D, MCTL is the tool provider and the vendor cloud is the hub) and its protocol is not MCP JSON-RPC.
- **Log redaction.** `internal/audit/redact.go` (`NewRedactingHandler`, `ScrubText`). Any later bridge code in this repository must add the access-point URL and token field names there.
- **Retained B1 harness.** Branch `spike/xiaozhi-protocol-sim-1409` at `7269b8f` (PR #1410, closed) contains `test/xiaozhi-sim/{harness.py,run.py,test_harness.py,README.md}` and `.github/workflows/xiaozhi-sim.yml`. It is a loopback-only Python simulator pinned to `78/xiaozhi-esp32@92d400d`. It covers device-facing WebSocket/Opus-envelope compatibility and device-as-MCP-server control. It does **not** cover cloud-side reverse publishing, so D1 is separate.

### Deployed state checked

- `mctl_get_service_status labs/portfolio`: Healthy, Synced, image `0.1.68`, host `labs-portfolio.mctl.ai`, port 80. Gitops `services/labs/portfolio/values.yaml` lists hosts `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. The `/mcp` endpoint is **not** served by this pod. Per `mctlhq/portfolio@a54d2bc` `src/content/adr/0007-public-mcp-on-a-worker.md` (accepted 2026-12-07), it is a Cloudflare Worker `portfolio-mcp` on the routes `dmitriimashkov.com/mcp` and `/mcp/`: anonymous, read-only, stateless, Workers Free limits, with a rate-limit binding that is "an abuse brake, not a strict global quota". The Worker is not in gitops; its live behaviour was not probed in this run.
- `mctl_get_service_status labs/pa-server`: Healthy, Synced, image `0.163.0`, has a database. Gitops `services/labs/pa-server/values.yaml`: LIVE since the 2026-12-03 cutover, `PA_ENABLED: "true"`, transit KEK `pa-connections`, `PA_BUDGET_USD_JOB: "0.25"`. Option D must not touch it.
- Gitops `services/labs/mctl-telegram/values.yaml`: image `0.163.0`. The comments state the server runs with `PA_ENABLED "false"` after the cutover.
- Gitops `services/labs/mctl-academy/values.yaml`: `ACADEMY_MCP: "on"`, `ACADEMY_MCP_AUTH: "on"`. Academy MCP is authenticated; a public subset is unverified (open question, D3 blocked).
- Gitops `services/labs/mctl-alice/values.yaml`: image `2.22.1`, one replica. Out of scope (no Alice actions).
- Gitops proposal on `main`: `agents-state/mctl-telegram/proposals/issue-1395-.../.status.yaml` = `proposed`, `updated_at 2026-11-22T10:37:28Z`, `requires_human_approval: true`. The orchestrator owns this write; this revision does not touch `.status.yaml`.
- No XiaoZhi, StackChan or bridge service exists in any tenant in `services/` (admins, karabu, labs, namax66, redloop listed).
- Not observed: the vendor console, the owner's device firmware version, the access-point status (reported Offline by the owner, OWNER_OBSERVED), vendor terms of service.

### Source ledger (pinned 2026-12-08)

| # | Source @ commit | Path | Claim | Class |
|---|---|---|---|---|
| L1 | `78/xiaozhi-esp32@aef367f23bea76b31ba5e95ce29efd8ed9a81a8c` (MIT) | `docs/websocket.md` ~L19, L95–98 | Headers `Authorization: Bearer`, `Protocol-Version`, `Device-Id` = **MAC address**, `Client-Id` = UUID reset on NVS erase or reflash | PROTOCOL_DOCUMENTED |
| L2 | same | `docs/websocket.md` L22–70, L164–207, L352–363 | hello with `features.mcp`; 10 s hello timeout; `listen`, `abort`, `tts` states; `type:"mcp"` wraps JSON-RPC | PROTOCOL_DOCUMENTED |
| L3 | same | `docs/mcp-protocol.md` L88, L138, L259–269 | Device-side MCP; `_meta` `io.modelcontextprotocol/protocolVersion "2026-07-28"`; `nextCursor` pagination; `withUserTools` "is a visibility filter, not authorization" | PROTOCOL_DOCUMENTED |
| L4 | same | `docs/mcp-usage.md` L23, L94, L118 | `AddUserOnlyTool` hides reboot/upgrade-class tools from the model unless `withUserTools=true` | PROTOCOL_DOCUMENTED |
| L5 | same and `@92d400d` | `main/protocols/websocket_protocol.cc` L108–126 | Binary downlink casts `BinaryProtocol2/3` and uses `payload_size` with no visible check against `len`; unchanged between pins | IMPLEMENTATION_OBSERVED (P1-DEVICE for A/B) |
| L6 | same | `docs/` listing | No document describes the cloud MCP access point | IMPLEMENTATION_OBSERVED (absence in docs only) |
| L7 | `78/mcp-calculator@c537f71d61fd73b47d6c8955b5df6d3721acf4e4` (no SPDX license detected) | `mcp_pipe.py` L44–45, L47–70, L109–130, L203–235, L246–249 | Vendor sample bridge: `websockets.connect(MCP_ENDPOINT)` with no headers (credential must be in the URI); stdio pipe of text JSON-RPC frames; exponential backoff 1 s to 600 s; HTTP upstream via the `mcp_proxy` subprocess with optional headers | IMPLEMENTATION_OBSERVED; vendor client behaviour IMPLEMENTATION_INFERRED |
| L8 | `StanleyChanH/MCP2Xiaozhi@0669797918e94889bc19b5e265a7b7d0dfbb8a97` (MIT, 4 stars, last push 2026-07-20) | `README.md` | Third-party relay for stdio/SSE/Streamable HTTP; "Xiaozhi server acts as an MCP client over a WebSocket"; drops malformed frames; backoff with jitter; claims no tool filtering | VENDOR_DOCUMENTED (third party); code not reviewed |
| L9 | `xinnan-tech/xiaozhi-esp32-server@a7d4df5754d16c36545d51beb98d56d8a42758ba` (MIT per API) | — | Community server for Option B; not re-reviewed in this revision | NOT_VERIFIED beyond license |
| L10 | `m5stack/StackChan@28b9f0c8bd6acd81cb3c70f1a93c3e373b39d400` (no SPDX detected), `m5stack/StackChan-BSP@e2f3b02dbe7f28e26a02adc72bef3aa2c545e4a0` (MIT) | — | K151 firmware choices (StackChan World vs XiaoZhi) per M5Stack docs | VENDOR_DOCUMENTED (from issue); not re-read |
| L11 | Owner report in #1395, 2026-12-08 | — | Owner has StackChan/CoreS3; console shows a WSS MCP access point, Offline; a token was exposed | OWNER_OBSERVED; firmware version NOT_VERIFIED |
| L12 | `mctlhq/portfolio@a54d2bcfc5799acefc49a026137272b0b0bdfab5` | `src/content/adr/0007-public-mcp-on-a-worker.md` | Anonymous, read-only, stateless MCP at `https://dmitriimashkov.com/mcp`; CPU P50 2.9 ms (0.1.63); compatibility rule fixtures | IMPLEMENTATION_OBSERVED (doc); live NOT_VERIFIED |
| L13 | docs.x.ai Grok Bot (from issue) | — | Talk to or voice-note the same persistent agent | VENDOR_DOCUMENTED, product reference only |
| L14 | mctlhq/.github#436, #451 | issue titles | #436 "MCTL Connect — Universal Local Bridge / Bring Your Own MCP" (OPEN); #451 "MCTL MCP Platform — self-service hosting & multi-tenant shared runtime" (OPEN) | OBSERVED (titles only) |

## Proposed solution

The proposed solution is a decision package plus two research artifacts that only exist on paper until separately approved: the D1 fixture design and the D2 pilot checklist.

### Three MCP roles that must never be conflated

1. **Device-side MCP** (L3, L4). The ESP32 is an MCP *server* of `self.*` tools (servo, volume, display, reboot), and its backend (vendor cloud, or A/B gateway) is the client. This is device control, not MCTL tool execution.
2. **Cloud-side reverse tool publishing (Option D)** (L7, L8). The vendor cloud is an MCP *client* that never dials out to the tool provider. Instead a bridge dials **out** to the vendor's WSS access point and serves MCP over that socket. The vendor's LLM can then call the bridge's tools together with the device's own `self.*` tools.
3. **MCTL self-hosted speech gateway (A/B).** MCTL terminates the device WebSocket and runs or brokers ASR/LLM/TTS itself.

### Option D architecture (proposed, not built)

    [StackChan, stock XiaoZhi firmware]
        | WSS (vendor-managed; device trusts vendor)
    [XiaoZhi vendor cloud: ASR -> LLM -> TTS, MCP client]
        ^ WSS, access-point URL with embedded bearer (L7)          <- trust boundary TB1: vendor
        |
    [thin bridge, owner host, outbound only]                       <- trust boundary TB2: owner host
        | method allowlist, tool pin, size/time caps, kill switch, audit digest
        v HTTPS Streamable HTTP, pinned host, no credentials
    [public read-only MCP: dmitriimashkov.com/mcp (Portfolio Worker)] <- TB3: public data only

Bridge rules (the D1 fixture asserts each one):

- **Outbound only.** No listener and no inbound port; MCTL infrastructure has no route to it (Edge Independence).
- **Methods.** Only `initialize`, `notifications/initialized`, `ping`, `tools/list` and `tools/call` are forwarded. Any other method (including `resources/*`, `prompts/*`, `sampling/*` and `elicitation/*` in either direction) gets JSON-RPC `-32601` locally.
- **Tool pin.** A committed allowlist of name, input-schema hash, description hash and annotations, following `internal/pa/catalog/pin.json`. `tools/list` returns the pinned, MCTL-authored description, never the upstream's text. An upstream drift (extra, missing or changed tool) returns an error, not a partial list (ADR 0011 I7/I9 pattern). The first pin holds at most 2 Portfolio read tools, all with `readOnlyHint: true`.
- **Pagination.** The bridge serves one page (pin size ≤ 10). An inbound `cursor` it did not issue gets `-32602` (L3 semantics).
- **Caps.** Inbound frame ≤ 16 KiB; a tool result over 8 KiB is refused (never trimmed); upstream timeout 5 s; at most 1 in-flight call; at most 30 calls per 10 minutes.
- **Ids.** A duplicate in-flight JSON-RPC `id` is rejected; responses are matched to outstanding ids only.
- **Upstream egress.** HTTPS only, one pinned host, DNS-pinned dial with private ranges denied, no redirects, proxy env ignored (the `internal/pa/egress` rules). No `Authorization` header is ever sent upstream (public server).
- **Credential.** The access-point URL is read from a file or OS keychain with mode 0600, never from argv or env dumps, and is redacted in every log line (host only). After the exposed token is rotated, the old one is assumed burned.
- **Kill switch.** One local flag file or env flag; when off, the bridge closes the socket and does not reconnect. Revocation of the vendor token is the upstream kill switch. A call in flight when the switch flips is fenced: its result is discarded and audited `fenced`, following ADR 0011 dispatch.
- **Reconnect.** Exponential backoff with jitter, 1 s to 300 s; after 5 consecutive auth failures it stops (no hammering with a revoked token).
- **Audit.** A local append-only JSONL file of timestamp, method, tool, args digest, result digest, outcome and latency. No transcript or result bodies (the bridge never sees audio or transcripts anyway).

### Threat-model delta (D only; separate from PA T1–T14 and from B1)

| ID | Threat | Mitigation | Residual |
|---|---|---|---|
| D-T1 | Leaked access-point URL lets anyone publish tools to the owner's device agent; tool descriptions become prompt injection into the vendor LLM, which also controls device `self.*` tools (servo, volume) | Rotate the exposed token before any live step; treat the URL as a secret; the owner checks the console for unknown connected tool sets before D2; D2 ends with rotation | Vendor console behaviour NOT_VERIFIED (G-D-CRED) |
| D-T2 | Vendor cloud (or someone with vendor access) calls bridge tools with arbitrary args | Pin plus read-only public upstream: worst case is a public read | Accepted for public data only |
| D-T3 | Private or personal data reaches the vendor | Only anonymous public upstreams; no personal MCP, no PA, no Telegram; the pin is reviewed per tool | None if the pin holds |
| D-T4 | Household or bystander voice triggers a call | Every tool is public and read-only, so no authority is exercised; misdelivery = speaking public facts | Accepted |
| D-T5 | Bridge host compromise | Bridge holds no MCTL credential; blast radius = vendor token + public reads | Vendor token rotation |
| D-T6 | Upstream SSRF or redirect through the bridge | Pinned host, no redirects, DNS-pinned dial | None expected |
| D-T7 | Resource abuse against the Portfolio Worker (Workers Free 100k/day) | Bridge rate cap 30 per 10 min; the Worker's own rate-limit binding | Negligible |
| D-T8 | Dependency creep: internal services start relying on the bridge or vendor | Edge Independence rule; no MCTL health check, alert or deploy gate references D | Reviewed per PR |
| D-T9 | Mistaking D for PA progress | No principal, consent or I2 change; #1412 (B3) remains the only path to PA voice | Governance |
| D-T10 | Device firmware downlink parsing (L5) | Not introduced by D: in D the device only talks to the vendor it already trusts. It remains P1-DEVICE for A/B, where MCTL would be the downlink sender | Firmware risk is the vendor's |

**Identity statement.** In D no person is ever authenticated. The vendor account authenticates the device to the vendor; the vendor token authenticates the bridge to the vendor; the bridge authenticates nobody and holds no authority beyond anonymous public reads. MAC (`Device-Id`, L1), `Client-Id`, voice, proximity and the vendor pairing are never identity for MCTL. Nothing in D can mint grants, and no model output is ever used to create a device credential.

### D1 synthetic reverse-bridge fixture (design only; implementation needs separate GO)

- **Location, if approved:** `test/xiaozhi-reverse-bridge-sim/` on its own branch, with its own CI workflow `.github/workflows/xiaozhi-reverse-bridge-sim.yml` (path-filtered, `permissions: contents: read`). It does not modify `test/xiaozhi-sim/` from #1410. Language: the bridge under test should be the same artefact a D2 pilot would run. Go (repo stack, `go test`) is preferred so it can reuse `internal/pa/egress`-style dialing and `internal/audit/redact.go`. A Python variant is acceptable only if the D2 bridge is Python too. Decided in task 5.
- **Components:** `fakevendor` (WebSocket server on `127.0.0.1:0` acting as MCP client); `bridge` (system under test); `fakeupstream` (Streamable HTTP MCP on `127.0.0.1:0` exposing `get_public_build_status` returning a fixed synthetic JSON document); a test-only egress override that admits loopback **only** under a build tag.
- **Fixtures:** `fixtures/pin.json` (one tool), `fixtures/upstream_tools_list.json`, `fixtures/drift_*.json`, `fixtures/frames/*.jsonl` (malformed, oversized, duplicate id, unknown method, foreign cursor). The token literal is `synthetic-fixture-only`.
- **Cases (assertions):** C1 initialize then list returns exactly the pin; C2 call success with the result digest matching; C3 upstream JSON-RPC error passed as an error; C4 unknown tool returns `-32602` with no upstream hit (upstream hit counter = 0); C5 non-allowlisted method returns `-32601` with no upstream hit; C6 malformed and oversized frames are dropped with an error and the socket stays alive; C7 duplicate in-flight id rejected; C8 upstream timeout returns an error in ≤ 5.5 s; C9 upstream drift fails the list; C10 vendor disconnect then reconnect within the backoff bound, with the session re-initialized; C11 auth-failure stop after 5 attempts; C12 kill switch during an in-flight call: the result is fenced, nothing is sent; C13 the log contains no token (grep on the captured log); C14 foreign `cursor` returns `-32602`; C15 replay of a completed id gets no second upstream call.
- **Command:** `go test ./test/xiaozhi-reverse-bridge-sim/... -run . -count=1`. No network: CI runs with outbound network denied, or the test asserts every dial is loopback.
- **Evidence output:** `evidence/d1-run.json` with `{suite_commit, upstream_pins:{xiaozhi_esp32, mcp_calculator}, cases:[{id, pass, duration_ms}], classification:"protocol_compatible_sim"}`.
- **Separation:** pass means `protocol_compatible_sim` with the *assumed* vendor behaviour. It does not mean vendor-compatible (D2), hardware-verified, or user-acceptable latency (D4).

### D2 to D5 (each separately approved)

- **D2 public-only Portfolio hardware pilot.** Preconditions: G-D-CRED (token rotated; stored 0600; never in an issue), G-D-VENDOR (vendor terms, retention, model providers and jurisdiction read and recorded; owner consent to the vendor data flow recorded), G-D-PIN (pin reviewed: Portfolio read tools only), G-D-FW (firmware version recorded from the device), G-D-EDGE (no MCTL dependency). Run: the owner starts the bridge on the owner host for a bounded window (≤ 7 days), asks scripted questions, records measurements, then rotates the token and stops the bridge.
- **D3 optional Academy public catalog.** Blocked until a public, unauthenticated Academy tool set is confirmed. Otherwise it never enters D.
- **D4 measurements** (hypotheses, not results): discovery success ≥ 99 % over 50 reconnects; call success ≥ 95 % over 100 calls; wake-to-first-audio p50 ≤ 1.5 s, p95 ≤ 3 s; end-to-end voice task p50 ≤ 4 s, p95 ≤ 8 s; bridge overhead p95 ≤ 300 ms; reconnect recovery ≤ 30 s p95; false activations ≤ 1 per 8 h idle; zero misdelivered non-public content (by construction); incremental MCTL cost per 100 turns ≈ USD 0 (Workers Free, no MCTL model call); vendor-side cost recorded as observed, never estimated.
- **D5 comparison.** Owner-run local bridge (the D2 shape) vs a managed multitenant transport (belongs to #451 if ever built) vs defer. It is coordinated with #436 (local bridge, BYO MCP), which owns any general "bring your own MCP to a hub" runtime. #1395 does not build one.

### Option matrix (summary)

| Criterion | A self-hosted gateway | B community server | C custom firmware | D vendor cloud + thin bridge | Telegram voice-first | DEFER |
|---|---|---|---|---|---|---|
| New MCTL runtime | Large (WS, Opus, ASR/LLM/TTS) | Medium (fork, Python stack) | Very large (firmware) | Tiny (one outbound process) | Medium (PA ingress voice, ASR) | None |
| Fork/license surface | MIT firmware only | MIT server fork | MIT BSP; StackChan license unclear | None if own bridge; `mcp-calculator` license unclear | None | None |
| Device downlink risk (L5) | MCTL becomes sender: P1-DEVICE | Same | Fixable | Vendor's | N/A | N/A |
| Data to third party | Chosen providers | Chosen providers | Chosen | **Vendor cloud sees all audio and results** | Telegram + PA provider (T13 change) | None |
| Private data allowed | Only after G-ID/G-DISC/G-ADR | Same | Same | **Never** | After T13 addendum | — |
| Russian-first | Provider choice | Provider choice | Provider choice | Vendor ASR NOT_VERIFIED | PA model + chosen ASR | — |
| Interruption/barge-in | Must build | Exists upstream | Must build | Vendor/firmware native | N/A (async) | — |
| Fleet mgmt | Must build | Partial | Must build | Vendor console | Telegram | — |
| PA compatibility | Needs I2 addendum | Same | Same | **None by design** | Closest (same principal) | — |
| Edge Independence | Owned | Owned | Owned | Must be enforced (D-T8) | Owned | — |
| Cost to first safe task | High | Medium-high | Very high | **Lowest** | Medium | Zero |

### Decision package

- **Decision: `REUSE_THIN_BRIDGE` (conditional).** "Reuse" means reusing the vendor's cloud speech stack and the vendor's published reverse-MCP pattern (L7), **with an MCTL-owned minimal bridge**. Third-party code is not run unreviewed: `mcp-calculator` has no detected license, and MCP2Xiaozhi is a single-maintainer transparent relay with no tool filtering claimed (L8). Authorized by acceptance of this package: nothing beyond D0. D1 needs its own owner GO; D2 to D5 each need their own.
- **P1 blockers (hard):** G-D-CRED (exposed token must be rotated; credential form unverified); G-D-VENDOR (vendor data flow and terms unread); for any PA or private use, G-ID, G-DISC and G-ADR from revision 2 remain DEFER; for A/B with a real device, P1-DEVICE (L5).
- **P2:** vendor access-point protocol details unverified (L6, L7): protocol version, pagination, limits; firmware version (L11); Russian ASR quality.
- **P3:** MCP2Xiaozhi maturity; Academy public subset; long-term vendor availability (Edge Independence keeps that harmless).
- **Telegram voice-first:** `DEFER` to a separate owner scope. It is the only path that keeps one PA principal, but it needs a PA ingress voice kind, a transcription provider and a `pa-data-flow` v2 (T13). It is not cheaper than D for a *public* first task, and it is the better long-term path for *private* tasks.
- **A/B/C:** unchanged from revision 2: A remains the candidate for a self-hosted future, B1 (#1409) is the only authorized harness, and B2 (#1411) and B3 (#1412) stay gated.

## Alternatives

- **SELF_HOSTED (Option A or B now).** Dropped for the next step. It needs Opus and ASR/LLM/TTS hosting, makes MCTL the sender into the unchecked binary parser (L5, P1-DEVICE), and cannot carry private data until G-ID/G-DISC/G-ADR close anyway. It costs more to reach the same public-only first task as D.
- **Run MCP2Xiaozhi or `mcp_pipe.py` as-is.** Dropped. `mcp_pipe.py` has no detected license and spawns `mcp_proxy` for HTTP upstreams. MCP2Xiaozhi is MIT but describes itself as a protocol-level relay with no allowlist or pin. Either would pass upstream descriptions and any tool straight to the vendor LLM. Pinned review can revisit MCP2Xiaozhi in task 3.
- **Reuse `internal/bridge` (Local Bridge relay).** Dropped. It has the wrong direction (MCTL is the hub), a custom envelope rather than MCP, and Telegram-bound `aud=bridge` tokens that must not be issued for a vendor-facing process.
- **NO_GO.** Not chosen. A public-only, credential-free bridge has a bounded blast radius, and the evidence gap is cheap to close with a synthetic fixture.
- **DEFER everything.** Not chosen for D0/D1, which are credential-free. It is chosen for all live and PA scopes.

## Platform impact

- **Migrations:** none. **Runtime changes:** none. **New repo or service:** none (D2's bridge would be an owner-run process, not a platform service).
- **Backward compatibility:** no API, tool surface (`docs/tool-descriptors*.json`) or PA behaviour changes. `pa-server` and `mctl-telegram` deployments are untouched.
- **Resource impact:** D1 would add one CI job (≤ 5 minutes, no network). D2 adds ≤ 30 requests per 10 minutes against the Portfolio Worker (Workers Free 100k/day).
- **Risks and mitigations:**
  - Proposal misread as approval: every task carries its barrier, and the old #1395 Temporal approve path must not be used (it would start the broad Tier 2 implementer).
  - Credential exposure: the token is rotated before any live step and stored outside the repository; redaction is required.
  - Vendor data flow: public data only, plus recorded owner consent.
  - Overwriting retained artifacts: revision 3 is written only by the orchestrator to the existing proposal path; PR #1410 and #2938 branches are read-only references.
  - Duplicate runtime with #436/#451: D5 is a comparison only.
