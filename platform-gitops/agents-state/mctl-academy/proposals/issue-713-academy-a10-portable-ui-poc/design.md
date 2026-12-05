# Design: issue-713-academy-a10-portable-ui-poc

Nothing here is built, installed or measured except where a number is cited.

## Recommendation

Expected verdict: **DEFER**. Academy's screens are fixed and deterministic, are
already portable through MCP Apps, and have tight size budgets. A2UI pays off
when layouts are composed at run time or one description must feed several
renderers; Academy has neither requirement today. Run the PoC only if a second
consumer is named (A10-D1).

## What exists

| Fact | Evidence |
| --- | --- |
| Academy views are single hand-written files: catalogue 15.8 KB raw, 4.7 KB gzip (budget 32/10 KiB); dashboard 28.1 / 7.7 KB (budget 40,960 / 12,288 B) | `docs/mcp-apps-conformance.md`; `docs/mcp-personal-dashboard.md` |
| A bridge from `ext-apps` was rejected for size (541,828 B raw, about 129 KB gzip) | `docs/mcp-apps-conformance.md` |
| Proposed session view budget 61,440 B raw, 16,384 B gzip | A8-D5 |
| A closed A2UI v1.0 catalog with whole-document validation and `textContent` rendering exists in a concept demo | mctl-getmatch `src/a2ui/catalog.ts` |
| Its hand-written renderer alone is 56,304 B raw, 16,833 B gzip -9, for a different, larger catalog (not comparable one to one) | mctl-getmatch `web/renderer.js` |
| #393 is research and coordination only; #430 is proposed product discovery; #376 is the portable MCP Apps host spike. No accepted portable UI contract was found in them; their comment threads were only sampled | issue bodies and recent comments read 2026-12-05 |
| MCTL Workspace is a proposed discovery (mctlhq/.github#416) and `NOT_RUN` as an Academy host | `docs/mcp-public-launch.md` host table |

## External facts (read 2026-12-05 through a page-fetch agent)

| Fact | Source |
| --- | --- |
| A2UI v1.0 is listed as current, last updated 2026-06-08 | https://a2ui.org/specification/v1.0-a2ui/ (partly summarized) |
| Declarative JSON, components from a registered catalog; functions are referenced by name with caller restrictions | https://a2ui.org/ and the specification page |
| Official renderers listed: React, Lit, Angular, Flutter, SwiftUI, Jetpack Compose; Vue only as community | https://a2ui.org/ , https://github.com/a2ui-project/a2ui |
| A guide describes rendering A2UI inside an MCP App sandboxed iframe; its sample is a community sample | https://a2ui.org/guides/a2ui-in-mcp-apps/ |
| MCP Apps spec 2026-01-26 is stable; the official host list does not establish A2UI support in any host | https://github.com/modelcontextprotocol/ext-apps , https://modelcontextprotocol.io/extensions/apps/overview |
| npm 0.17.0: `@a2ui/web_core` unpacked 11,403,782 B and depends on `lit`, `zod` and signals; `@a2ui/lit` unpacked 1,284,479 B and depends on `web_core`. Package sizes, not bundle sizes | `npm view`, 2026-12-05 |
| The community sample linked by the MCP Apps guide emits A2UI v0.8 messages with `@a2ui/angular` 0.10.x (as the guide states); the guide's own walkthrough shows v1.0 and v0.9.1. The PoC needs v1.0, so the sample is not a v1.0 proof | https://a2ui.org/guides/a2ui-in-mcp-apps/ , sample `server.py` partly consistent |

Not verified: that the 0.17.0 packages render v1.0 documents, bundled size of an
official renderer, whether it runs without
`eval` and external assets, its accessibility, maturity labels.

## Alternatives

| | V0 native (no A2UI) | V1 A2UI doc, own renderer | V2 A2UI doc, official renderer |
| --- | --- | --- | --- |
| New code | none | projection, validator, renderer | projection, bundling |
| New dependency | none | none | Lit and A2UI packages (a new framework) |
| Portability gain | MCP Apps hosts | the document could feed another renderer | same, plus conformance to the reference |
| Main risk | per-screen markup | second UI stack to maintain | size, CSP, upgrade churn |
| Shippable under this proposal | already is | no | no, measurement only |

## PoC shape

- Location: `spikes/a2ui/` in mctl-academy, outside `package.json`
  dependencies. V2's packages are pinned in the spike's own lockfile and need the
  owner's yes (A10-D2). The default is an unmerged branch. If it is merged, the
  repository tooling sees it and the PR must handle that:
  - `eslint .` lints it unless `spikes/**` is added to `eslint.config.mjs`
    ignores; `prettier --check .` likewise unless added to `.prettierignore`;
  - `tsconfig.check.json` and the test scripts do not include it, so its checks
    need their own command and are not CI gates;
  - there is no `.dockerignore`: the builder stage's `COPY . .` copies it into
    the build context and builder layer. The runner stage copies only listed
    paths, so it is not in the image; add a `.dockerignore` entry or accept this,
    and assert its absence in the image smoke;
  - the Trivy filesystem scan of `security.yml` scans the whole tree, so a spike
    lockfile can turn it red (expected from its configuration, not run).
- Screen: the personal dashboard for one course (counts, domain rows,
  recommendation, three actions). It is already released, read-only and free of
  bank content. A mock results screen is added only with synthetic fixtures if
  A8 has defined it (A10-D3).
- Data flow: synthetic `academy_get_progress` result -> pure
  `toA2ui(result)` -> `createSurface` / `updateComponents` / `updateDataModel`
  -> renderer -> existing bridge. Same input, same bytes.
- The same whole-document validator and negative fixtures apply to V1 and V2.
- Profile: at most Column, Row, Card, Text, a progress row, Button. No
  `callRendererFunction`, `callAgentFunction`, remote catalog, image or URL
  outside the view's existing link allowlist.
- Contract reuse: follow the getmatch pattern (closed catalog, whole-document
  validation) and `@mctlhq/ui` tokens as inlined values. Anything proposed as a
  shared MCTL contract goes back to #393/#376 as input, not as a change here.

## Threat model

| Threat | Control and test |
| --- | --- |
| Unknown or crafted component, prop, binding | reject whole document; fuzz fixtures |
| Markup or script in data strings | text nodes only; injection fixtures; static scan |
| Action escalation | action id maps to a fixed tool and argument shape; no document-supplied tool name |
| Link exfiltration | existing allowlist; document URLs ignored |
| Remote catalog or asset, `eval` | `connect-src 'none'`, no `unsafe-eval`, network log must be empty |
| Oversized or cyclic document | node count, depth and byte limits |
| Prompt injection via text shown to a model | the view sends nothing to the model context |

## Thresholds for ADOPT (all required, fixed before measuring)

1. A named second consumer with an owner who will use the same document.
2. Variant total within the compared view's existing size budget.
3. Numbers and actions identical to V0 on the parity fixtures.
4. Keyboard and 320 px behaviour equal to V0 in jsdom and headless Chromium
   with the official `AppBridge`; both protocol eras.
5. No CSP relaxation, no network request, all negative fixtures red when the
   validator is disabled.
6. `L(variant) <= L(V0)`. `L` counts non-blank lines that are not comment-only,
   by one script committed with the thresholds, after copies of every counted
   file have been formatted by one pinned prettier version with the repository's
   `.prettierrc.json`. Both sides count the same categories of hand-maintained
   source: view document with its inline markup, styles, script and bridge code;
   projection of the tool result into the screen model; validator; renderer or
   renderer glue; bundling configuration. A category a side does not have counts
   zero. For `L(V0)` this is `dashboard-widget.html` at the pinned SHA. Excluded
   on both sides: server resource registration, flags and metadata (V0's
   `dashboard-widget.mjs`; a variant registers nothing), shared server
   projections, tests, fixtures, third-party packages and generated output. The
   committed script lists the counted files per side. Screens: the personal
   dashboard; the mock results screen is added to both sides only under A10-D3
   (b).

Thresholds apply per variant, with the `NOT_RUN` rule in `requirements.md`.
Otherwise DEFER, with the reopen condition written down.

## Telegram Mini App

DEFER, not part of the PoC. No requirement or evidence justifies it, and it
would need a Telegram identity path into Academy, which is a new sign-in
surface. Reopen only with its own proposal (A10-D5).

## Cost

No service, database or inference. Engineering: small for V0/V1, extra for V2.
Time box: one PR or branch; stop at the report.

## Dependencies and GO/NO-GO

A8 is a manifest predecessor and cannot currently be accepted while D2/D3 stand,
so A10 is not startable until the owner changes that. Recommend keeping the
dependency: nothing is lost by waiting.

- GO now: independent review.
- GO later: A8 complete (or an owner manifest change), A10-D1 yes, fresh digest.
- NO-GO: shipping any A2UI path, new runtime dependency, platform contract
  change, Mini App.
- Stop: a variant needs a CSP or sandbox relaxation, network access or
  model-authored documents.

## Open owner decisions

1. A10-D1 Run the PoC: (a) only when a second consumer is named, else record
   DEFER on this analysis; (b) run it anyway after A8. Recommend (a).
2. A10-D2 V2 official renderer: (a) dev-only in an isolated spike, measured;
   (b) skip V2 and mark `NOT_RUN` (V2 cannot then be ADOPT; V1 is still judged
   on its own measurements). Recommend
   (a) if the PoC runs.
3. A10-D3 Screen: (a) dashboard only; (b) also synthetic mock results.
   Recommend (a).
4. A10-D4 Thresholds above: adopt or change before any measurement. Recommend
   adopt.
5. A10-D5 Telegram Mini App: (a) DEFER; (b) separate research item. Recommend
   (a).
