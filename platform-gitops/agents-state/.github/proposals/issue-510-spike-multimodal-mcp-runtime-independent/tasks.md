# Tasks: issue-510-spike-multimodal-mcp-runtime-independent

All tasks are research or documentation in `mctlhq/.github` only. No changes in
mctl-mcp-runtime, mctl-api, mctl-agents, mctl-telegram or gitops. No paid calls.

- [ ] 1. Pin evidence. Record the commit SHAs read (mctl-mcp-runtime `6c14532`,
  plus deployed `f16de59`; mctl-api `89e6621`; mctl-agents `8fbdb5c`; mctl-telegram
  `2313451`). Map the deployed tags (telegram `0.171.1`, agents-worker `1.117.5`,
  mctl-api) to commits where possible, and otherwise mark them `not observed`.
  Confirm with the owner that path/line citations from the private runtime may
  appear in the public report. — DoD: an evidence table in the report with one row
  per repo: SHA, source, deployed tag, mapping status.
- [ ] 2. Contract section (depends on 1). Quote the MCP connector page (beta header
  `mcp-client-2026-11-21`, tool-calls-only, public HTTP, ZDR not-eligible, the
  always/may left-out lists, the injection warning) and the vision limits page
  (bytes, pixels, count), with the retrieval date. Mark every unstated limit
  `not stated`. — DoD: every number in the report's limits section cites a doc
  line or is marked as a proposal.
- [ ] 3. Loss-point table (depends on 1). Turn R1-R8, A1-A6, G1-G6 and T1-T6 from
  design.md into permalinks at the pinned SHAs, each classified as LOSS, LIMIT,
  LOG_RISK, PASS_THROUGH or INACCESSIBLE. Read the pinned `mark3labs/mcp-go`
  versions (v1.0.0, v1.4.0, v1.7.0) to confirm that `ImageContent`, `AudioContent`,
  `EmbeddedResource` and `ResourceLink` exist and how they serialize. — DoD: no
  table row without a permalink. SDK support is recorded per version.
- [ ] 4. Compatibility matrix (depends on 2, 3). Content types x hops, with cells
  `model-visible / host-only / text-fallback / dropped / unknown`. Each `unknown`
  (for example Codex CLI image tool results, or Claude Code CLI handling in G3) names
  its blocker. MCP Apps rows are marked host-only and referred to #393. — DoD: the
  matrix covers text, image, audio, resource, resource_link, structuredContent and
  ui://, across at least 9 hops.
- [ ] 5. Offline reference model (depends on 2). Under
  `docs/spikes/multimodal-mcp-runtime/`: generated synthetic fixtures plus
  `digests.json`, `relay.py`, `to_messages.py`, `visual_subject.py` and unittest
  files. Use the stdlib only, with no network. Generate the fixtures with a
  committed script. — DoD: `python3 -I -m unittest discover
  docs/spikes/multimodal-mcp-runtime` passes locally, and the output is pasted
  into the report.
- [ ] 6. Threat model and limits (depends on 2, 3). Cover MIME/magic, bytes, pixel
  budget before decode, animated GIF, decompression bomb, visual prompt injection,
  tenant isolation, redaction (A3 non-text passthrough on error results), no base64
  in logs (G4 `print(message)`), cost and latency (tokens per image from the vision
  doc), and unsupported-provider fallback. — DoD: each threat names a control, a
  fixture or test that shows it, and the repo/line where a later implementation
  would apply it.
- [ ] 7. Visual review design (depends on 4, 5). A capture step bound to PR
  `head_sha`, viewport, DPR, browser version, URL path and per-screenshot SHA-256,
  feeding an ADR 025 receipt (mctl-agents `orchestrator/review_receipts.py`) under
  .github#281 `review-contract`. Compare with `codex-review.yml` head binding and
  `claude-review.yml` COMMIT SHA evidence. State that it adds no required check and
  no new authority. — DoD: a report section with the subject schema, the stale rule
  and a side-by-side comparison table.
- [ ] 8. Gated live test plan (depends on 5). One request, a non-ZDR org, a model
  newer than 4.7, a throwaway public MCP server serving one fixture, and a cost
  ceiling under USD 0.10. Define pass and fail signals (`image` block versus left-out
  text) and teardown. — DoD: a written procedure marked "requires separate owner
  approval"; not executed.
- [ ] 9. Reuse/gap map and amendment drafts (depends on 3, 4, 6, 7). Comment texts
  for mctl-telegram#671, #672, #1586, .github#393, #414, #236, #418, #424 and #281.
  Draft only; nothing is posted without owner OK. — DoD: each draft names what it
  adds and links the report. No new issue duplicates any of them.
- [ ] 10. Verdict and index (depends on all). Proposed verdict: DEFER for production
  enablement, GO for the bounded offline fixture, with criteria for flipping to GO.
  Add the `AGENTS.md` "Spikes" entry. — DoD: the report header states the verdict
  and the flip criteria. The index line matches the format of the existing entries.
- [ ] 11. Independent review (depends on 10). Open the PR; `codex-review / review`
  and the Claude review run on the PR head. Address findings before the owner
  decision. — DoD: both reviews are green or answered on the final head SHA.

## Tests

- [ ] T1. A synthetic PNG passes through `relay.py` unchanged (SHA-256 of the
  decoded data equals `digests.json`).
- [ ] T2. A PNG whose header declares 30000x30000 is withheld before decode, with
  reason `pixels`. Peak memory stays bounded; the test checks that no decode is
  called.
- [ ] T3. A file declared `image/png` with JPEG magic, and an SVG, are withheld with
  reason `mime`.
- [ ] T4. Bytes over the cap are withheld with reason `bytes`.
- [ ] T5. Captured log output contains the digest and dimensions and no base64
  substring of the fixture (regex over all log records).
- [ ] T6. `to_messages.py` output matches the documented `mcp_tool_result` image
  block shape. A withheld image becomes a single `text` block.
- [ ] T7. `visual_subject.py`: the same inputs give the same `content_digest`;
  changing `head_sha`, viewport or one screenshot byte changes it; a stale check
  against a new head reports STALE.
- [ ] T8. An unsupported-provider fallback yields text with digest and dimensions,
  never base64.
- [ ] T9. The injection fixture is only ever referenced by digest in the report
  (grep check).

## Rollback

All output is documentation and an offline fixture in `mctlhq/.github`. Revert the
PR to remove the report, the reference model and the `AGENTS.md` line. No amendment
is posted, and no runtime, gitops or provider state changes, so there is nothing
else to undo. If an amendment comment was posted after owner OK, delete or edit
that comment.
