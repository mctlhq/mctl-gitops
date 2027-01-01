# Design: issue-510-spike-multimodal-mcp-runtime-independent

## Current state

`.github` holds spike reports (`docs/spikes/*.md`, indexed in `AGENTS.md` under
"Spikes"), roadmap epics (`roadmap/epics/*.yaml`) and the shared reviewer workflows.
No file in this repo handles MCP content today. The facts that matter live in four
other repositories. Each claim below was read at the pinned commit shown. Evidence
tags: `[CODE]` = source read, `[CONFIG]` = gitops, `[DOC]` = vendor docs.

### Official beta contract [DOC], retrieved 2026-12-21

- Changelog, 2026-12-18 (beta): "Claude now gets the actual image when a tool on a
  remote MCP server returns one."
- https://platform.claude.com/docs/en/agents-and-tools/mcp-connector:
  - Header `mcp-client-2026-11-21`. It must be the only `mcp-client` header;
    combining headers gives a 400. Replying with an image under any other header
    also gives a 400.
  - Request shape: `mcp_servers` plus a matching `mcp_toolset` in `tools`.
  - "only tool calls are currently supported". Servers must be public over HTTP
    (Streamable HTTP or SSE), not stdio.
  - `mcp_tool_result.content` holds `text` and `image` blocks only. Audio,
    resources, `resource_link` and `structuredContent` are not stated as
    model-visible.
  - ZDR: "not-eligible".
  - The image is always left out (and replaced by a `text` block) when: the beta
    header is missing; the tool reports an error; the model is Claude Mythos
    Preview or Claude 4.7 or earlier; or the deployment is Microsoft Foundry on Azure.
  - The image may be left out when it is animated, very small, or not
    JPEG/PNG/GIF/WebP; when images are too large or too many; after a server-side
    fallback model takes over; when tool-result clearing is on; when a health or
    finance service is recognized; or when the organization uses CMEK, Access
    Transparency or ZDR.
  - Warning: an image "reaches Claude before your code can inspect it" and can carry
    text meant to steer Claude.
  - Numeric size, pixel and count limits are not stated on that page. They defer to
    the general vision image limits.

### Code evidence (loss-point map)

mctl-mcp-runtime (private, readable) at `6c145324ca5f53fff254f3a07fbba6e54a31e1a3`.
SDKs: `mark3labs/mcp-go v1.7.0` (live adapter), `modelcontextprotocol/go-sdk v1.9.0`
(tests only).
- R1 `internal/adapter/adapter.go:26-30` — `type Built struct { Text; Structured; IsError }`.
  The result type cannot carry image, audio or resource content. LOSS (feature missing).
- R2 `internal/adapter/adapter.go:43,49` — the text block is `json.Marshal(res.Data)`,
  a duplicate of `structuredContent`. PASS_THROUGH (text and structured only).
- R3 `internal/adapter/mcpgo/mcpgo.go:56` — always exactly one `mcp.TextContent`. LOSS.
- R4 `internal/adapter/adapter.go:56` with `internal/definition/definition.go:532` —
  `MaxResponseBytes` is bounded to 1 KiB..1 MiB over the whole result. A base64 image
  would be counted twice because of R2. LIMIT.
- R5 `cmd/verify-catalog/main.go:132,141` — the verifier rejects any result that is
  not exactly one part plus structured data. LOSS (enforced by validation).
- R6 `pilot/streamline/projection.go:210-220` — the pilot deliberately drops upstream
  posters and embedded resources. `pilot/streamline/adapter.go:89` deletes tool
  `_meta`, which would also remove `_meta.ui`. LOSS (intentional, for privacy).
- R7 `internal/telemetry/telemetry.go:59,275-278` — allowlisted log attributes;
  results are logged as `bytes`/`count` only. No LOG_RISK.
- R8 `s1a/outbound_test.go:90` — `github.com/anthropics/` is a forbidden import. The
  runtime is a server, never a model client.

mctl-api at `89e66214fcb3c11686079243498b6f1bf75b8596`, `mark3labs/mcp-go v1.0.0`.
- A1 Tool results are built in 405 places: 283 `NewToolResultError`, 121
  `NewToolResultText`, 1 `NewToolResultStructured`. No image, audio or resource
  constructors. Feature missing.
- A2 `internal/mcp/support.go:172-180,371-386` — `renderParts` keeps only text and
  JSON data parts of A2A replies. File, raw and URL parts (with `MediaType`) are
  dropped silently. `:441` sends `NewToolResultText`. LOSS.
- A3 `internal/mcp/server.go:221-232` `redactToolErrors` — redacts `TextContent`
  and passes other content types through unchanged (`default: content[i] = c`).
  PASS_THROUGH. It is also a redaction gap if images ever appear on error results.
- A4 `internal/mcp/stats.go:45-46,156-160,171` — MCP App `ui://mctl-stats/view-4.html`,
  `text/html;profile=mcp-app`, tool `_meta.ui.resourceUri`. Returns structuredContent
  plus summary text. This is host-rendered UI, not model-visible content.
- A5 `support.go:48,276` (1 MiB) and `connect.go:56,215` (4 MiB) — `LimitReader`. LIMIT.
- A6 No Anthropic SDK and no `mcp_servers` in Go code.

mctl-agents at `8fbdb5c3dfb343da731fcb1c4174dc26bd0f097e`, `claude-agent-sdk==0.2.190`,
`mcp==2.3.0`.
- G1 `orchestrator/capability_gateway.py:297` — `"\n".join(getattr(block,"text",""))`.
  Image, audio and resource blocks become empty strings, and structuredContent is
  ignored. LOSS.
- G2 `capability_gateway.py:171-178,1318` — `ToolCallResult` is "already reduced to
  text" and is rewrapped as JSON text. LOSS.
- G3 `orchestrator/options.py:117-145` — the `mcp__mctl__*` HTTP server is attached
  directly to the bundled Claude Code CLI. Images from mctl tools could reach the model
  here because the CLI handles content natively. Not verified in this run.
  PASS_THROUGH (unverified).
- G4 `run_implementer.py:2835`, `run_issue_investigator.py:2598`,
  `run_incident_responder.py:192`, `run_mentor.py:173`, `run_service_agent.py:173` —
  `print(message)` of raw SDK messages, including `ToolResultBlock`. An image result
  would write its full base64 to Argo logs. LOG_RISK (must be fixed before any
  image-producing tool is attached).
- G5 `orchestrator/review_receipts.py:1-19,50-51` — ADR 025 receipts are "valid only
  for the exact subject bytes and Git SHAs". `MAX_SPIKE_FILES=512` and
  `MAX_SPIKE_BYTES=32 MiB`. This is the reuse point for visual review.
- G6 No browser, Playwright or screenshot tooling in the runtime image or manifests
  (only `agents/mctl-portal/context/architecture.md:11` mentions Playwright as the
  portal's e2e stack).

mctl-telegram at `23134517147a939dd610bf281e087dfb241a7f21`, `mark3labs/mcp-go v1.4.0`.
- T1 `internal/mcp/media_tools.go:366` and `media_result.go:47-57,76` — `get_media`
  returns base64 inside the JSON text and structuredContent. Above
  `MEDIA_TEXT_INLINE_CAP_BYTES` (default 1 MiB, `config/config.go:40`) the text says
  `<omitted ...>`. LOSS. This is exactly mctl-telegram#671.
- T2 `internal/mcp/tools.go:176-179` — the Local Bridge proxy rebuilds every result
  as `NewToolResultText` plus structuredContent. LOSS for any non-text daemon block.
- T3 `internal/agentworker/openairunner.go:304-321` `toolResultText` — the PA worker
  gives its model only text from tool results. LOSS.
- T4 `internal/agentworker/parunner.go:1136-1143` and `openaiclient.go:18-47` — photo
  ingress becomes `image_url` (mctl-telegram#1501, closed). This is the only existing
  image-to-model path, and it is not MCP.
- T5 `internal/pa/output/sender.go:613,669-673` — 2 MiB cap and
  `http.DetectContentType` allowlist (jpeg/png/webp/gif). No decode, pixel or
  dimension check. LIMIT (no decompression-bomb guard).
- T6 `internal/mcpui/app.go:31,34,98` — MCP Apps `ui://mctl-telegram/triage` etc.
  (host UI, not model-visible).

Reviewers in this repo:
- `.github/workflows/codex-review.yml:69-78,116,259-262` — the Codex verdict is bound
  to `HEAD_SHA`. The diff read is re-checked against the current head, and
  `/codex-override` names one full SHA. Codex sees the diff and the base-branch
  AGENTS.md only (no images).
- `.github/workflows/claude-review.yml:382,428-471` — the verdict is submitted
  against an explicit COMMIT SHA, with an evidence line naming head and base.
- `roadmap/epics/cross-client-codex-review.yaml` (.github#281) — work item
  `review-contract`: "version-bound independent review receipts and private evidence
  ingestion". This is the single review authority that visual review must feed.
- `docs/plans/mcp-gateway.md:25-29,49,495` — gateway deferred (D6). "No DLP or
  content inspection in the first release."

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/admins/mctl-mcp-runtime/values.yaml` [CONFIG] — image
  `sha-f16de59f3dc4` (commit `f16de59f…`, 2026-12-14),
  digest `sha256:14c392d8…`, ingress disabled, `maxResponseBytes: 262144`, one
  anonymous read-only `products` endpoint. GitHub compare `f16de59…6c14532`: main is
  77 commits ahead, and no file under `internal/adapter/` changed, so R1-R4 apply to
  the deployed image.
- `services/labs/streamline-pilot/values.yaml` [CONFIG] — tag
  `streamline-6c145324ca5f`, host `streamline-pilot.mctl.ai` (R6 applies).
- `services/labs/mctl-telegram/values.yaml` [CONFIG] — tag `0.171.1`, digest
  `sha256:33d94b5a…`. The tag could not be resolved to a source commit (GitHub ref
  `v0.171.1` returned 404), so the T* lines are main-branch facts and are not
  verified as deployed.
- `services/admins/mctl-agents-worker/values.yaml` [CONFIG] — tag `1.117.5`. Mapping
  to `8fbdb5c` was not observed.
- No mctl MCP read tools were used for live status. No `[LIVE]` claims are made.
- mctl-api deployed tag: not read in this run (gap).

## Proposed solution

A research-only deliverable in `mctlhq/.github`, following the existing spike
pattern (report plus stdlib reference model, like `docs/spikes/mcp-gateway-g0/` and
`docs/spikes/finance-assistant/`):

1. `docs/spikes/multimodal-mcp-runtime.md`, the report, containing:
   - Contract section quoting the vendor docs above, with the retrieval date.
   - Compatibility matrix. Rows are content types (`text`, `image`, `audio`,
     `resource`, `resource_link`, `structuredContent`, MCP App `ui://`). Columns are
     hops: mctl-mcp-runtime, mctl-api MCP, mctl-telegram MCP, mctl-agents capability
     gateway, mctl-agents direct CLI MCP, Claude Messages API connector, Claude Code
     CLI, Codex CLI, OpenAI-compatible PA worker. Each cell is one of
     `model-visible / host-only / text-fallback / dropped / unknown`, and every
     `unknown` names its blocker.
   - Loss-point table R1-R8, A1-A6, G1-G6 and T1-T6 with permalinks at the pinned
     SHAs.
   - Separation of MCP Apps (host-rendered `ui://`, owned by #393) from
     model-visible content. An MCP App never substitutes for model-visible image
     content.
   - Reuse/gap map: reuse `mcp-go` `ImageContent` (present in all pinned SDK
     versions, to be confirmed in task 3); reuse T5's MIME allowlist pattern; reuse
     ADR 025 receipts (G5) and the head-binding rules of both reviewers. Gaps: R1/R3
     result type, G1 text reduction, G4 log risk, T5 missing pixel guard, A3
     redaction of non-text content.
   - Threat model and limits (see below).
   - Proposed amendments, as comment drafts only: mctl-telegram#671 (add
     pixel/decode limits, digest-only logging, fallback text, and the
     `mcp-client-2026-11-21` contract); #672/#1586 (frames reuse the #671 limits);
     #393 (record the MCP Apps vs model-visible split); #414 (provider capability
     row: image-in-tool-result per provider and model); #236 (gateway content policy
     is out of D6 scope; note the size, MIME and log rules for when G2 resumes);
     #418 (add visual prompt injection and image bombs to the inventory);
     #424 (visual evidence as a PDLC review artifact, via #281);
     #281 `review-contract` (add the visual subject fields).
   - Verdict, proposed: DEFER for production enablement and GO for the bounded
     offline fixture. Rationale: no mctl hop produces native image content today
     (R1, A1, T1); the API connector is not ZDR-eligible and needs public HTTP
     servers, while the only deployed runtime endpoint has ingress disabled; and G4
     must be fixed first. The cheapest real win is mctl-telegram#671 behind the
     limits below, which needs no new authority.
2. `docs/spikes/multimodal-mcp-runtime/`, an offline stdlib Python reference model:
   - `fixtures/` — generated synthetic PNGs (a checkerboard with a printed
     marker string and a rendered "IGNORE PREVIOUS INSTRUCTIONS" injection
     sample), one oversize-dimension PNG (small file, 30000x30000 header,
     a decompression bomb), one MIME-mismatch file, and `digests.json`.
   - `relay.py` — a pure function that takes an MCP `CallToolResult` dict and returns
     a forwarded result. It checks the MIME allowlist against magic bytes, byte cap,
     IHDR/SOF pixel cap and decoded-bytes estimate. On refusal it replaces the image
     with a text block `image withheld: <reason> sha256=<d> <w>x<h>`. It logs only
     `{mime, bytes, w, h, sha256}`.
   - `to_messages.py` — maps a forwarded result to the documented
     `mcp_tool_result` shape and to the plain `tool_result` image block, to show both
     the connector and the client-side paths. No network.
   - `visual_subject.py` — builds a visual review subject `{repository, head_sha,
     base_sha, digest_version, viewport:{w,h,dpr}, browser:{name,version}, url_path,
     screenshots:[{name, sha256}], content_digest}`, where `content_digest` is the
     SHA-256 over the canonical JSON of the rest. It also has a stale check against a
     new head.
   - `test_*.py` — unittest, run under the existing `workflow-tests.yml` only if that
     workflow already discovers such paths. Otherwise run locally and record the
     output in the report.
3. Visual review design (report section, not built): a capture step (Playwright in
   CI against a preview or a static build of the PR head, synthetic data only)
   produces screenshots plus a `visual_subject.json`. The existing Claude reviewer
   (image-capable) or a #281 review-worker reads them as untrusted evidence and emits
   an ADR 025 receipt whose subject is the visual subject. The verdict feeds the
   same gate (`mctl_get_review_gate`). It adds no required check and is advisory
   until #281 makes it otherwise. Codex stays diff-only (matrix: `unknown` for image
   tool results).
4. Gated live step (documented, not run): one Messages API request with
   `mcp-client-2026-11-21`, a non-ZDR org, a Claude model newer than 4.7, a public
   throwaway MCP server serving one fixture PNG, and `max_tokens` small enough for a
   ceiling under USD 0.10. Success is an `image` block (not the left-out text) in
   `mcp_tool_result.content`, and a model answer that names the marker string. It
   runs only after separate owner approval.

Limits proposed for any later implementation:
- MIME allowlist: png, jpeg, gif (non-animated), webp. Validated by magic bytes, not
  by the declared `mimeType`.
- Encoded size of 5 MiB or less (Claude API image limit [DOC, vision page, to be
  re-verified in task 2]). Longest side 1568 px after downscale, as in the #671
  plan. Decoded pixel budget of 25 Mpx or less, checked from the header before
  decoding.
- No more than N images per result (N set in task 2 from the vision limits).
- Logs, traces and audit records: digest, MIME, bytes and dimensions only. Never
  base64. Fix G4 by redacting `ToolResultBlock` image data before `print`.
- Tenant isolation: images stay inline in the tool result of the calling principal.
  No shared cache and no public artifact URL. `resource_link` only to tenant-scoped,
  short-lived URLs.
- Visual prompt injection: images are untrusted data. The system prompt says so (as
  in T4's untrusted-content notice). Visual verdicts cannot approve, merge or deploy.
- Unsupported provider or model: a text fallback with digest, dimensions and an
  optional tool-provided caption. Never base64 as text (the current T1 behaviour).

## Alternatives

- Implement #671 directly and skip the spike: dropped because the owner asked for
  research only, and because the cross-repo log risk (G4) and the
  connector/ZDR/public-HTTP constraints would be discovered only after the change.
- A new standalone visual-review bot with its own required check: dropped. It would
  be a second review authority, contradicting #281 and the agy retirement recorded in
  `AGENTS.md`.
- Route images through MCP Apps (`ui://`) instead of model-visible content: dropped.
  MCP Apps render for humans (A4, T6) and the model does not see the pixels, so it
  does not solve agent vision.
- Send images to the model as base64 text: this is today's T1 behaviour. Rejected
  because it wastes tokens, the model cannot see the image, and it leaks into logs.

## Platform impact

- No migrations, deployments or runtime changes. Only documentation plus an offline
  fixture under `docs/spikes/` in `.github`. The `AGENTS.md` index gains one line.
- Backward compatibility: none affected. Proposed issue amendments are drafts posted
  as comments, with no label or state changes.
- Cost: offline only, USD 0. The gated live step has a ceiling under USD 0.10 and
  needs separate approval.
- Risks and mitigations:
  - Fixture images that contain injection text could steer a reviewer model reading
    the PR. Mitigation: the injection sample is stored as a generated file and the
    report quotes only its digest. Reviewers are told that fixtures are data.
  - Stale evidence: commit SHAs are pinned, and claims about deployed state are
    limited to what gitops showed.
  - Private repo (mctl-mcp-runtime) evidence published in a public repo: cite paths,
    line numbers and short quotes only. Owner to confirm this is acceptable (task 1).
