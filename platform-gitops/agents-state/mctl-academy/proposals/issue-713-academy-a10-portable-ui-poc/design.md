# Design: issue-713-academy-a10-portable-ui-poc

Nothing here is built, installed or measured except where a number is cited.

## Verdict

**DEFER** (current, A10-D1 as decided on 2026-12-05: the PoC runs only when a
second consumer is named; none is). Academy's screens are fixed and
deterministic, are already portable through MCP Apps, and have tight size
budgets. A2UI pays off when layouts are composed at run time or one description
must feed several renderers; Academy has neither requirement today.

Reopen condition: a second consumer with an owner who will use the same
document is named. Naming one does not start the PoC: A8 must also be complete
(or a later owner manifest change merged), the digest fresh and a separate owner
GO given.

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

## External facts (read 2026-12-05)

| Fact | Source |
| --- | --- |
| A2UI v1.0 specification, "Last Updated: Jun 8, 2026" | https://a2ui.org/specification/v1.0-a2ui/ |
| Declarative JSON, components from a registered catalog; functions are referenced by name with caller restrictions | https://a2ui.org/ and the specification page (read through a page-fetch agent) |
| Official renderers listed: React, Lit, Angular, Flutter, SwiftUI, Jetpack Compose; Vue only as community | https://a2ui.org/ , https://github.com/a2ui-project/a2ui (read through a page-fetch agent) |
| A guide describes rendering A2UI inside an MCP App sandboxed iframe. Its community sample currently emits v0.8 messages with `@a2ui/angular` 0.10.x; the walkthrough shows v1.0 and v0.9.1. The PoC needs v1.0, so the sample is not a v1.0 proof | https://a2ui.org/guides/a2ui-in-mcp-apps/ |
| MCP Apps spec 2026-01-26; the official host list was not found to establish A2UI support in any host | https://github.com/modelcontextprotocol/ext-apps , https://modelcontextprotocol.io/extensions/apps/overview (host list read through a page-fetch agent) |
| npm 0.17.0: `@a2ui/web_core` unpacked 11,403,782 B and depends on `lit`, `zod` and signals; `@a2ui/lit` unpacked 1,284,479 B and depends on `web_core`. Package sizes, not bundle sizes | `npm view` |
| Static reading of the 0.17.0 packages: `web_core` registers a `1.0` protocol adapter and ships a v1.0 basic catalog (`catalogs/basic/v1`); the `@a2ui/lit` README directs v1.0 users to its package root. `@a2ui/lit` has no `v1_0` subpath. No rendering was executed | npm tarballs |

### Bundle size evidence relevant to A10-D2

Static esbuild bundles (minified, ESM) of `@a2ui/web_core` and `@a2ui/lit`
0.17.0 with their dependencies; nothing from them was executed. Raw / gzip
bytes. Two independent measurements on 2026-12-05 with entry files that differ,
so the figures differ; neither is the PoC measurement of task 5.

| Bundle | Fact check recorded on #713 | Re-measurement for this revision (esbuild 0.28.2, gzip -9) |
| --- | --- | --- |
| processor and surface, no components | 466,377 / 122,473 | 411,651 / 111,238 |
| five components | 551,150 / 143,442 | 497,507 / 132,814 |
| basic catalog | 586,230 / 154,371 | 532,905 / 144,228 |

The re-measurement entry imports `MessageProcessor` from `@a2ui/web_core` and
`A2uiSurface` from `@a2ui/lit`; "five" adds a catalog of Column, Row, Card,
Text and Button, "basic" adds `basicCatalog`. Against the dashboard budget of
40,960 / 12,288 B even the smallest figure is about nine to ten times over, so
V2 is very likely to fail the size threshold. In both re-measured end bundles
(no components, basic catalog) a text search found no `eval(`, `new Function`,
`fetch(`, `XMLHttpRequest` or `WebSocket`; a text search is not a CSP or
network proof.

This does not change A10-D2, which stays (a): if the PoC runs, V2 is built in an
isolated spike and measured. A V2 FAIL on size is the expected result, not a
recorded one; until measured V2 is `NOT_RUN`. If the PoC is ever started, the
owner may be asked again whether to skip V2 (A10-D2 (b)); that would be a new
decision.

Not verified: that an official renderer actually draws v1.0 documents, whether
it runs under the view's CSP, its accessibility, maturity labels.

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
  dependencies. V2's packages are pinned in the spike's own lockfile as
  development dependencies of the isolated spike (A10-D2 (a)). The default is an
  unmerged branch. If it is merged, the
  repository tooling sees it and the PR must handle that:
  - `eslint .` lints it unless `spikes/**` is added to `eslint.config.mjs`
    ignores; `prettier --check .` likewise unless added to `.prettierignore`;
  - `tsconfig.check.json` and the test scripts do not include it, so its checks
    need their own command and are not CI gates;
  - there is no `.dockerignore`: the builder stage's `COPY . .` copies it into
    the build context and builder layer. The runner stage copies only listed
    paths, so it is not in the image; add a `.dockerignore` entry or accept this,
    and assert its absence in the image smoke;
  - the Trivy filesystem scan of `security.yml` scans the whole tree. It fails
    only on a fixable CRITICAL finding (`severity: CRITICAL`,
    `ignore-unfixed: true`, version v0.69.3), and by default that Trivy version
    does not report development dependencies of a `bun.lock`
    (`docs/guide/coverage/language/nodejs.md` at v0.69.3). So a spike lockfile
    can turn it red through a non-development dependency with such a finding;
    for another lockfile format check its default first. Not run.
- Screen: the personal dashboard for one course (counts, domain rows,
  recommendation, three actions). It is already released, read-only and free of
  bank content. Dashboard only (A10-D3); no mock results screen.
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

## Thresholds for ADOPT (all required)

Adopted as written below on 2026-12-05 (A10-D4), before any PoC measurement. The
bundle figures above are prior evidence and move no threshold.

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
   (b), which was not chosen.

Thresholds apply per variant, with the `NOT_RUN` rule in `requirements.md`.
Otherwise DEFER, with the reopen condition written down.

## Telegram Mini App

DEFER (A10-D5), not part of the PoC. No requirement or evidence justifies it,
and it would need a Telegram identity path into Academy, which is a new sign-in
surface. Reopen only with its own proposal.

## Cost

No service, database or inference. Engineering: small for V0/V1, extra for V2.
Time box: one PR or branch; stop at the report.

## Dependencies and GO/NO-GO

A8 is a manifest predecessor and X1 keeps it (mctlhq/.github#461 does not change
A10). A8 cannot currently be accepted while D2/D3 of #707 stand. Nothing is lost
by waiting.

- GO now: independent review.
- GO later, only if all hold: a second consumer is named, A8 is complete (or a
  later owner manifest change is merged), a fresh digest and a separate owner
  GO.
- NO-GO: running the PoC without a named consumer, shipping any A2UI path, new
  runtime dependency, platform contract change, Mini App.
- Stop: a variant needs a CSP or sandbox relaxation, network access or
  model-authored documents.

## Owner decisions (2026-12-05, recorded on #713)

The owner accepted every recommendation. Recording them approves nothing to be
built.

| Decision | Outcome | Not chosen |
| --- | --- | --- |
| A10-D1 run the PoC | only when a second consumer is named, else DEFER; none is named, so DEFER | run it anyway after A8 |
| A10-D2 V2 official renderer | if the PoC runs: dev-only in an isolated spike, measured | skip V2 |
| A10-D3 screen | dashboard only | also synthetic mock results |
| A10-D4 thresholds | adopted as written, before any measurement | changed thresholds |
| A10-D5 Telegram Mini App | DEFER | separate research item |
| X1 manifest | A10 stays behind A8 | |
