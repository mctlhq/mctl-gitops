# Spike: Multimodal MCP Runtime and independent visual review (research only)

## Context

On 2026-12-18 Anthropic published a beta in which the Messages API MCP connector
gives Claude the actual image that a remote MCP tool returns, instead of a line of
text saying an image was returned. This changelog entry (https://claude.com/changelog/mcp-tool-images-on-the-messages-api)
is the issue's source. The beta header is `mcp-client-2026-11-21`, the only image
content type named is `image` (JPEG, PNG, GIF, WebP), and the documented list of
cases where the image is left out includes ZDR or CMEK organizations, tool errors,
Claude 4.7 or earlier models, Foundry on Azure, server-side fallback models,
tool-result clearing, and servers recognized as health or finance services. The
owner recorded GO_RESEARCH on 2026-12-21 for a research-only spike. The spike maps
how MCP `text`, `image`, `audio`, `resource`, `resource_link` and
`structuredContent` move end-to-end through the mctl MCP runtime
(`mctlhq/mctl-mcp-runtime`; the issue's "mctl-runtime" does not exist under that
name), mctl-api, mctl-agents and mctl-telegram. It records each place where
model-visible content is lost, with file and line evidence. It also designs two
synthetic proofs: (a) native `ImageContent` passed through an mctl-operated MCP
endpoint to the Claude Messages API, and (b) independent visual review of browser
screenshots bound to an exact PR HEAD, viewport and artifact digest.

This matters for two reasons. First, today's mctl surfaces turn images into text
(for example base64 inside JSON text, mctl-telegram#671), so agents cannot see
screenshots, charts or photos. Second, the existing independent-review contract
(.github#281, `cross-client-codex-review` epic, work item `review-contract`) reviews
code diffs only. The spike must extend that one review authority to visual
evidence, not create a second one. It must also not duplicate .github#393 (MCP Apps
/ A2UI / AG-UI alignment), #236 (mcp-gateway, deferred by decision D6), #414
(multi-provider gateway), #424 (AI-native PDLC), #418 (security tooling inventory)
or mctl-telegram#671, #672, #1501, #1586.

## User stories

- AS the platform owner I WANT a GO/DEFER/NO-GO recommendation that rests on
  file/line evidence and on the official beta contract SO THAT I can decide
  whether to fund native multimodal MCP content without paying for live tests first.
- AS an agent author I WANT a compatibility matrix of content type x hop
  (MCP server, mctl-mcp-runtime, mctl-api MCP server, mctl-agents, mctl-telegram,
  Claude Messages API connector, Claude Code CLI, Codex CLI) SO THAT I know
  which content reaches which model and where it is lost.
- AS a reviewer of UI pull requests I WANT a visual review receipt bound to the PR
  HEAD SHA, viewport, browser build and screenshot digest SO THAT a visual verdict
  cannot be reused for a different commit or artifact.
- AS a security owner I WANT explicit limits and threat controls (MIME, byte size,
  pixel dimensions, decompression bombs, visual prompt injection, tenant isolation,
  redaction, no base64 in logs) SO THAT enabling images does not open a new data
  exfiltration or injection path.
- AS the owner of existing issues (#393, #236, #414, #424, #418, mctl-telegram#671,
  #672, #1586) I WANT proposed amendments rather than new parallel issues SO THAT
  scope is not duplicated.

## Acceptance criteria (EARS)

Report and evidence

- WHEN the spike report is delivered THE SYSTEM SHALL contain
  `docs/spikes/multimodal-mcp-runtime.md` in `mctlhq/.github` with a compatibility
  matrix, a reuse/gap map, a loss-point table, a threat model, a bounded test plan,
  proposed issue amendments and one verdict from {GO, DEFER, NO_GO} for
  production enablement. A separate GO/NO_GO may be given for the offline fixture
  scope, together with the criteria that would flip the production verdict. It SHALL also
  have an `AGENTS.md` "Spikes" index entry, in the format of the existing entries.
- WHEN a loss point is listed THE SYSTEM SHALL cite repository, pinned commit SHA,
  path and line, and classify it as one of LOSS (feature missing), LIMIT,
  LOG_RISK, PASS_THROUGH, or INACCESSIBLE (code could not be read).
- IF a repository or file could not be read THEN THE SYSTEM SHALL record it as
  INACCESSIBLE and SHALL NOT record the feature as absent.
- WHEN the report states a fact about the Anthropic beta contract THE SYSTEM SHALL
  quote the official documentation page (platform.claude.com MCP connector) with
  its retrieval date, and SHALL mark anything not stated there as `not stated`.
- WHEN the report states a deployed fact THE SYSTEM SHALL name the gitops path or
  read-only mctl tool call it came from, tagged `[CONFIG]` or `[LIVE]`.

Synthetic image fixture

- WHEN the image fixture is built THE SYSTEM SHALL use only synthetic, generated
  images (no customer or real screenshot data), and SHALL commit their SHA-256
  digests next to the images.
- WHEN the offline fixture test runs THE SYSTEM SHALL prove, without any network or
  paid call, that a reference MCP server returns `{"type":"image","data":...,"mimeType":...}`
  and that the reference relay preserves it byte-for-byte (digest equality).
- WHILE no separate owner approval exists THE SYSTEM SHALL NOT call the Claude
  Messages API or any other paid endpoint. The live step SHALL be written down as a
  gated, single-request procedure with a cost ceiling.
- IF the reference relay receives an image above the byte, pixel or decoded-size
  limit, or with a MIME type outside {image/png, image/jpeg, image/gif, image/webp}
  or that does not match the magic bytes, THEN THE SYSTEM SHALL replace it with a
  text block that states the reason and the digest, and SHALL NOT forward the bytes.

Visual review

- WHEN a visual review is designed THE SYSTEM SHALL bind its subject to the existing
  review-receipt subject fields (`repository`, `head_sha`, `base_sha`,
  `content_digest`, `digest_version`) and add viewport, device scale factor, browser
  name/version, URL path and per-screenshot SHA-256. It SHALL NOT define a new
  verdict authority or a new required check.
- IF the PR HEAD moves after the screenshots were captured THEN THE SYSTEM SHALL
  treat the visual review as STALE for the new head. This is the same rule as the
  existing Codex and Claude review head binding.
- WHILE an image is model-visible THE SYSTEM SHALL treat any text inside it as
  untrusted data. A visual verdict SHALL NOT be able to approve, merge or deploy.

Safety and cost

- WHILE images flow through any mctl component THE SYSTEM SHALL NOT write base64
  image data to logs, traces or audit records. Only the MIME type, byte length,
  dimensions and SHA-256 may be logged.
- WHILE a tenant-scoped tool returns an image THE SYSTEM SHALL keep it within the
  calling principal's tenant, with no cross-tenant cache or artifact URL.
- IF the selected provider, model or organization setting cannot receive images
  (for example ZDR, Claude 4.7 or earlier, Codex CLI) THEN THE SYSTEM SHALL fall back
  to a text block with the digest, dimensions and an optional caption or OCR text
  produced by the tool. It SHALL NOT silently drop the image, and SHALL NOT send
  base64 as text.

Process

- WHEN the report is complete THE SYSTEM SHALL obtain an independent review through
  the existing reviewer path (Codex `codex-review / review` on the PR, plus the
  Claude review) before the owner decision.

## Out of scope

- Any implementation in mctl-mcp-runtime, mctl-api, mctl-agents, mctl-telegram or
  gitops. Any production mutation, deployment or flag flip.
- Paid live calls to the Claude Messages API, OpenAI or any other provider. These
  are only described as gated steps.
- Audio/video model input (mctl-telegram#672, #1586 own video). Audio is only
  mapped in the matrix.
- Rendering MCP Apps UI (`ui://` resources) for humans. That belongs to #393. Here
  it is only separated from model-visible content.
- A new review authority, a new required status check, or reviving the retired agy
  reviewer.
- Gateway routing work (#236 G1-G5 stay deferred under D6).

## Open questions

- Repository name: the issue says "mctl-runtime". The only matching repository is
  the private `mctlhq/mctl-mcp-runtime` (deployed as `admins/mctl-mcp-runtime`).
  The spike assumes this is the intended one. If another private runtime exists,
  the reuse/gap map must be extended.
- ZDR status of the mctl Anthropic organization is not observable from code. If ZDR
  is on, the connector always leaves images out, and the live proof is meaningless
  until that changes. The owner must state it before the gated live test.
- Codex CLI image input for MCP tool results is not established from its official
  documentation in this run. The matrix marks it `unknown` until it is verified.
- Whether visual review should run in the existing `claude-review.yml` job (Claude
  is image-capable) or as a separate evidence producer feeding the same receipt.
  The proposal assumes a separate capture step plus the existing reviewer, decided
  in task 7.
- `mctl-mcp-runtime` is private, but the report lives in the public `.github`
  repo. The proposal cites only paths, lines and short quotes. The owner should
  confirm this is acceptable, or say that private evidence moves to #281's private
  evidence ingestion.
- Deployed-versus-read commits: the mctl-telegram tag `0.171.1` and the
  mctl-agents-worker tag `1.117.5` were not mapped to the commits read. The
  deployed mctl-api tag was not read. Loss points for those repos are main-branch
  facts until task 1 maps them.
- Screenshot capture host: CI runners versus the preview environment. Credentials
  and tenant data in a preview could appear in screenshots. The proposal assumes
  synthetic fixtures and public preview routes only.
